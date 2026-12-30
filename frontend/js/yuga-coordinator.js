(function () {
    const TOKEN_KEY = "yuga_coord_token";
    const state = { tab: "dashboard", stats: null, events: [], list: null, pending: [], detail: null, error: "", page: 1, filters: {}, deleteOpen: false };

    function token() { return sessionStorage.getItem(TOKEN_KEY) || ""; }
    function esc(value) {
        return String(value == null ? "" : value).replace(/[&<>'"]/g, function (ch) {
            return ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", "'": "&#39;", '"': "&quot;" })[ch];
        });
    }
    async function api(path, options) {
        const opts = options || {};
        const headers = Object.assign({ Authorization: "Bearer " + token() }, opts.headers || {});
        const response = await fetch(path, Object.assign({}, opts, { headers: headers, cache: "no-store" }));
        const type = response.headers.get("content-type") || "";
        if (!response.ok) {
            const data = await response.json().catch(function () { return {}; });
            const detail = data.detail;
            let message = "Request failed";
            if (typeof detail === "string" && detail) message = detail;
            else if (Array.isArray(detail) && detail.length) {
                message = detail.map(function (item) { return item.msg || "Invalid filter"; }).join("; ");
            }
            throw new Error(message);
        }
        if (type.indexOf("application/json") !== -1) return response.json();
        return response.blob();
    }
    function filterQuery(extra) {
        const params = new URLSearchParams();
        const source = Object.assign({}, state.filters, extra || {});
        Object.keys(source).forEach(function (key) {
            const value = source[key];
            if (value != null && String(value).trim() !== "") params.set(key, String(value).trim());
        });
        return params.toString();
    }
    function download(blob, name) {
        const url = URL.createObjectURL(blob);
        const link = document.createElement("a");
        link.href = url; link.download = name; link.click();
        URL.revokeObjectURL(url);
    }

    function loginView(message) {
        document.getElementById("coordApp").innerHTML =
            '<div class="yuga-coord-card yuga-coord-login"><p class="yuga-coord-muted">YUGA\'27</p><h1>Coordinator login</h1>' +
            (message ? '<p class="yuga-coord-error">' + esc(message) + "</p>" : "") +
            '<form class="yuga-coord-form" id="coordLogin"><label>Username<input name="username" autocomplete="username" required></label>' +
            '<label>Password<span style="display:flex;gap:0.4rem"><input id="coordPass" name="password" type="password" autocomplete="current-password" required><button type="button" class="yuga-coord-btn ghost" id="coordToggle">Show</button></span></label>' +
            '<button class="yuga-coord-btn" type="submit">Login</button></form>' +
            '<p><a href="yuga.html" style="color:#fff">Back to YUGA\'27</a></p></div>';
        document.getElementById("coordToggle").addEventListener("click", function () {
            const input = document.getElementById("coordPass");
            const show = input.type === "password";
            input.type = show ? "text" : "password";
            this.textContent = show ? "Hide" : "Show";
        });
        document.getElementById("coordLogin").addEventListener("submit", async function (event) {
            event.preventDefault();
            const fd = new FormData(event.target);
            try {
                const response = await fetch("/api/yuga/coordinator/login", { method: "POST", body: fd });
                const data = await response.json().catch(function () { return {}; });
                if (!response.ok) throw new Error(data.detail || "Invalid username or password");
                sessionStorage.setItem(TOKEN_KEY, data.access_token);
                boot();
            } catch (err) {
                sessionStorage.removeItem(TOKEN_KEY);
                loginView(err.message);
            }
        });
    }

    function passwordView(message) {
        document.getElementById("coordApp").innerHTML =
            '<div class="yuga-coord-card yuga-coord-login"><p class="yuga-coord-muted">YUGA\'27</p><h1>Change coordinator password</h1>' +
            '<p>The initial password must be changed before using the dashboard.</p>' +
            (message ? '<p class="yuga-coord-error">' + esc(message) + "</p>" : "") +
            '<form class="yuga-coord-form" id="coordPassword"><label>Current password<input name="current_password" type="password" autocomplete="current-password" required></label>' +
            '<label>New password<input name="new_password" type="password" autocomplete="new-password" required></label>' +
            '<button class="yuga-coord-btn" type="submit">Update password</button></form>' +
            '<p><button type="button" class="yuga-coord-btn ghost" id="coordPasswordLogout">Back to login</button></p></div>';
        document.getElementById("coordPasswordLogout").addEventListener("click", function () {
            sessionStorage.removeItem(TOKEN_KEY);
            loginView();
        });
        document.getElementById("coordPassword").addEventListener("submit", async function (event) {
            event.preventDefault();
            try {
                const data = await api("/api/yuga/coordinator/password", { method: "POST", body: new FormData(event.target) });
                if (data && data.access_token) sessionStorage.setItem(TOKEN_KEY, data.access_token);
                boot();
            } catch (err) {
                passwordView(err.message);
            }
        });
    }

    function shell(content) {
        const tabs = [["dashboard", "Dashboard"], ["registrations", "Registrations"], ["payments", "Payment Verification"], ["reports", "Reports"]];
        document.getElementById("coordApp").innerHTML =
            '<div class="yuga-coord-wrap"><div style="display:flex;justify-content:space-between;gap:1rem;flex-wrap:wrap;align-items:center">' +
            '<div><p class="yuga-coord-muted">WHERE SKILL MEETS TECHNOLOGY</p><h1>YUGA\'27 Coordinator Dashboard</h1></div>' +
            '<button class="yuga-coord-btn ghost" id="coordLogout">Logout</button></div>' +
            '<div class="yuga-coord-tabs">' + tabs.map(function (tab) {
                return '<button type="button" data-tab="' + tab[0] + '" class="' + (state.tab === tab[0] ? "is-on" : "") + '">' + tab[1] + "</button>";
            }).join("") + "</div>" +
            (state.error ? '<p class="yuga-coord-error">' + esc(state.error) + "</p>" : "") + content + "</div>";
        document.getElementById("coordLogout").addEventListener("click", async function () {
            try { await api("/api/yuga/coordinator/logout", { method: "POST" }); } catch (err) { /* ignore */ }
            sessionStorage.removeItem(TOKEN_KEY);
            loginView();
        });
        document.querySelectorAll("[data-tab]").forEach(function (button) {
            button.addEventListener("click", function () { state.tab = button.getAttribute("data-tab"); state.detail = null; state.deleteOpen = false; state.error = ""; render(); });
        });
    }

    function statsHtml() {
        const s = state.stats || {};
        const items = [
            ["Total registrations", s.total], ["Genuine registrations", s.genuine], ["Test registrations", s.test],
            ["School registrations", s.school], ["College registrations", s.college],
            ["Verified payments", s.verified], ["Pending payments", s.pending], ["Rejected payments", s.rejected],
            ["Free registrations", s.free], ["Amount collected", "Rs. " + (s.verified_amount || 0)],
        ];
        const counts = (s.event_counts || []).map(function (item) {
            return '<div class="yuga-coord-stat"><span>' + esc(item.title) + "</span><strong>" + esc(item.count || 0) + "</strong></div>";
        }).join("");
        return '<div class="yuga-coord-stats">' + items.map(function (item) {
            return '<div class="yuga-coord-stat"><span>' + item[0] + "</span><strong>" + esc(item[1] || 0) + "</strong></div>";
        }).join("") + "</div>" + (counts ? '<h3 style="margin:1rem 0 0.6rem">Event-wise registrations</h3><div class="yuga-coord-stats">' + counts + "</div>" : "");
    }

    function filtersHtml() {
        const f = state.filters;
        return '<form class="yuga-coord-filters" id="coordFilters">' +
            '<input name="q" placeholder="Name or Registration ID" value="' + esc(f.q || "") + '">' +
            '<select name="event_id"><option value="">All events</option>' + state.events.map(function (event) {
                return '<option value="' + event.id + '"' + (String(f.event_id) === String(event.id) ? " selected" : "") + ">" + esc(event.title) + "</option>";
            }).join("") + "</select>" +
            '<select name="education"><option value="">School / College</option><option' + (f.education === "School" ? " selected" : "") + '>School</option><option' + (f.education === "College" ? " selected" : "") + ">College</option></select>" +
            '<select name="payment_status"><option value="">All payment statuses</option>' +
            ["Payment Required", "Pending Verification", "Verified", "Rejected", "Free Registration"].map(function (status) {
                return "<option" + (f.payment_status === status ? " selected" : "") + ">" + status + "</option>";
            }).join("") + "</select>" +
            '<select name="registration_type"><option value="">Genuine / Test</option>' +
            '<option value="genuine"' + (f.registration_type === "genuine" ? " selected" : "") + ">Genuine Registration</option>" +
            '<option value="test"' + (f.registration_type === "test" ? " selected" : "") + ">Test Registration</option></select>" +
            '<input type="date" name="date_from" value="' + esc(f.date_from || "") + '"><input type="date" name="date_to" value="' + esc(f.date_to || "") + '">' +
            '<button class="yuga-coord-btn" type="submit">Apply filters</button></form>';
    }

    function tableHtml(items) {
        if (!items.length) return '<p class="yuga-coord-muted">No registrations match these filters.</p>';
        return '<table class="yuga-coord-table"><thead><tr><th>Registration ID</th><th>Student</th><th>Type</th><th>Education</th><th>School/College</th><th>Events</th><th>Fee</th><th>Payment</th><th>Date</th><th></th></tr></thead><tbody>' +
            items.map(function (row) {
                return "<tr><td>" + esc(row.public_id) + "</td><td>" + esc(row.student_name) + "</td><td>" + esc(row.registration_type || "Genuine Registration") + "</td><td>" + esc(row.education) + "</td><td>" +
                    esc(row.institution_name) + "</td><td>" + esc((row.events || []).join(", ")) + "</td><td>" + esc(row.total_fee) + "</td><td>" +
                    esc(row.payment_status) + "</td><td>" + esc((row.created_at || "").replace("T", " ").slice(0, 16)) +
                    '</td><td><button class="yuga-coord-btn ghost" data-open="' + row.id + '">Open</button></td></tr>';
            }).join("") + "</tbody></table>";
    }

    function feeBreakdown(row) {
        const rows = row.event_rows || [];
        if (!rows.length) return "<p>Fee breakdown: —</p>";
        return "<p>Fee breakdown</p><ul>" + rows.map(function (item) {
            return "<li>" + esc(item.event_title) + " · " + esc(item.fee_category) + " · Rs. " + esc(item.fee_amount) + "</li>";
        }).join("") + "</ul>";
    }

    function deleteDialog(row) {
        if (!state.deleteOpen) return "";
        return '<div class="yuga-coord-modal" id="coordDeleteModal"><div class="yuga-coord-card yuga-coord-dialog">' +
            "<h2>Delete Registration</h2>" +
            "<p>Registration ID: <strong>" + esc(row.public_id) + "</strong></p>" +
            "<p>Student name: <strong>" + esc(row.student_name) + "</strong></p>" +
            "<p>This permanently removes the registration, selected events and payment record.</p>" +
            '<form class="yuga-coord-form" id="coordDeleteForm">' +
            '<label>Reason for deletion<input name="reason" required minlength="4" placeholder="Why is this registration being deleted?"></label>' +
            '<label>Type the registration ID to confirm<input name="confirm_public_id" required autocomplete="off"></label>' +
            '<label>Type the student name to confirm<input name="confirm_name" required autocomplete="off"></label>' +
            '<label><input type="checkbox" name="confirm_final" value="1" required> I confirm this registration should be permanently deleted.</label>' +
            '<div style="display:flex;gap:0.5rem;flex-wrap:wrap"><button class="yuga-coord-btn" type="submit">Permanently delete</button>' +
            '<button class="yuga-coord-btn ghost" type="button" id="coordDeleteCancel">Cancel</button></div></form></div></div>';
    }

    function detailHtml(row) {
        return '<div class="yuga-coord-card"><button class="yuga-coord-btn ghost" id="coordBack">Back</button><h2>' + esc(row.public_id) + "</h2>" +
            "<p>" + esc(row.student_name) + " · " + esc(row.education) + " · " + esc(row.institution_name) + " · " + esc(row.standard_or_branch) + "</p>" +
            "<p>" + esc(row.email) + " · " + esc(row.phone) + "</p>" +
            "<p>Registration type: <strong>" + esc(row.registration_type || "Genuine Registration") + "</strong></p>" +
            "<p>Registration date: " + esc((row.created_at || "").replace("T", " ").slice(0, 16)) + "</p>" +
            feeBreakdown(row) +
            "<p>Total fee: " + esc(row.total_fee) + " · Payment: " + esc(row.payment_status) + "</p>" +
            "<p>UTR: " + esc(row.utr || "—") + "</p>" +
            (row.verified_by ? "<p>Verified by: " + esc(row.verified_by) + (row.verified_at ? " · " + esc(row.verified_at.replace("T", " ").slice(0, 16)) : "") + "</p>" : "") +
            (row.rejection_reason ? "<p>Rejection reason: " + esc(row.rejection_reason) + "</p>" : "") +
            (row.screenshot_available ? '<p><img alt="Payment screenshot" style="max-width:280px;border-radius:12px" src="/api/yuga/coordinator/registrations/' + row.id + '/screenshot" id="coordShot"></p>' : "") +
            '<div style="display:flex;gap:0.5rem;flex-wrap:wrap"><button class="yuga-coord-btn" id="coordPdf">View registration PDF</button>' +
            (row.payment_status === "Pending Verification" ? '<button class="yuga-coord-btn" id="coordVerify">VERIFY PAYMENT</button><button class="yuga-coord-btn ghost" id="coordReject">REJECT PAYMENT</button>' : "") +
            '<button class="yuga-coord-btn ghost" id="coordMarkGenuine">Mark as Genuine Registration</button>' +
            '<button class="yuga-coord-btn ghost" id="coordMarkTest">Mark as Test Registration</button>' +
            (row.can_delete ? '<button class="yuga-coord-btn" id="coordDelete">Delete Registration</button>' : '<p class="yuga-coord-muted">Verified paid registrations can only be deleted with administrator authorization.</p>') +
            '</div><label>Verification notes<textarea id="coordNotes" rows="3" style="width:100%;margin-top:0.4rem"></textarea></label></div>' +
            deleteDialog(row);
    }

    async function render() {
        try {
            if (state.tab === "dashboard") {
                state.stats = await api("/api/yuga/coordinator/stats");
                shell('<div class="yuga-coord-card">' + statsHtml() + "</div>");
            } else if (state.tab === "registrations") {
                state.events = await api("/api/yuga/coordinator/events");
                if (state.detail) {
                    shell(detailHtml(state.detail));
                    bindDetail();
                    return;
                }
                state.list = await api("/api/yuga/coordinator/registrations?" + filterQuery({ page: state.page, page_size: 20 }));
                shell('<div class="yuga-coord-card">' + filtersHtml() + tableHtml(state.list.items || []) +
                    '<p class="yuga-coord-muted">Page ' + state.list.page + " · " + state.list.total + " records</p>" +
                    '<button class="yuga-coord-btn ghost" id="coordPrev">Previous</button> <button class="yuga-coord-btn ghost" id="coordNext">Next</button></div>');
                bindList();
            } else if (state.tab === "payments") {
                state.pending = await api("/api/yuga/coordinator/payments/pending");
                if (state.detail) {
                    shell(detailHtml(state.detail));
                    bindDetail();
                    return;
                }
                shell('<div class="yuga-coord-card"><h2>Pending paid registrations</h2>' +
                    (state.pending.length ? state.pending.map(function (row) {
                        return '<div class="yuga-coord-card"><strong>' + esc(row.public_id) + "</strong> · " + esc(row.student_name) +
                            "<p>" + esc((row.events || []).join(", ")) + " · Rs. " + esc(row.total_fee) + "</p><p>UTR: " + esc(row.utr || "—") +
                            "</p><p>" + esc(row.submitted_at || "") + " · " + esc(row.payment_status) + "</p>" +
                            '<button class="yuga-coord-btn ghost" data-open="' + row.id + '">Review</button></div>';
                    }).join("") : '<p class="yuga-coord-muted">No pending payments.</p>') + "</div>");
                document.querySelectorAll("[data-open]").forEach(function (button) {
                    button.addEventListener("click", function () { openDetail(Number(button.getAttribute("data-open"))); });
                });
            } else {
                state.events = await api("/api/yuga/coordinator/events");
                shell('<div class="yuga-coord-card"><h2>DOWNLOAD REGISTRATION REPORTS</h2>' + filtersHtml() +
                    '<div style="display:flex;gap:0.5rem;flex-wrap:wrap">' +
                    '<button class="yuga-coord-btn" data-xls="all">Excel: all registrations</button>' +
                    '<button class="yuga-coord-btn" data-xls="school">Excel: school</button>' +
                    '<button class="yuga-coord-btn" data-xls="college">Excel: college</button>' +
                    '<button class="yuga-coord-btn" data-xls="verified">Excel: verified</button>' +
                    '<button class="yuga-coord-btn" data-xls="pending">Excel: pending</button>' +
                    '<button class="yuga-coord-btn" data-xls="rejected">Excel: rejected</button>' +
                    '<button class="yuga-coord-btn" data-xls="free">Excel: free</button>' +
                    '<button class="yuga-coord-btn ghost" data-pdf="all">PDF: complete list</button>' +
                    '<button class="yuga-coord-btn ghost" data-pdf="event">PDF: event-wise</button>' +
                    '<button class="yuga-coord-btn ghost" data-pdf="payments">PDF: payments</button>' +
                    '<button class="yuga-coord-btn ghost" data-pdf="education">PDF: school/college</button>' +
                    '<button class="yuga-coord-btn ghost" data-pdf="stats">PDF: statistics</button></div></div>');
                bindReports();
            }
            state.error = "";
        } catch (err) {
            if (String(err.message).toLowerCase().indexOf("login") !== -1 || String(err.message).toLowerCase().indexOf("session") !== -1) {
                sessionStorage.removeItem(TOKEN_KEY);
                loginView(err.message);
                return;
            }
            state.error = err.message;
            shell('<div class="yuga-coord-card"><p>Could not load this section.</p></div>');
        }
    }

    function bindList() {
        document.getElementById("coordFilters").addEventListener("submit", function (event) {
            event.preventDefault();
            state.filters = Object.fromEntries(new FormData(event.target).entries());
            state.page = 1;
            render();
        });
        document.querySelectorAll("[data-open]").forEach(function (button) {
            button.addEventListener("click", function () { openDetail(Number(button.getAttribute("data-open"))); });
        });
        document.getElementById("coordPrev").addEventListener("click", function () { if (state.page > 1) { state.page -= 1; render(); } });
        document.getElementById("coordNext").addEventListener("click", function () { state.page += 1; render(); });
    }

    async function openDetail(id) {
        state.detail = await api("/api/yuga/coordinator/registrations/" + id);
        render();
    }

    function bindDetail() {
        document.getElementById("coordBack").addEventListener("click", function () { state.detail = null; state.deleteOpen = false; render(); });
        document.getElementById("coordPdf").addEventListener("click", async function () {
            const blob = await api("/api/yuga/coordinator/registrations/" + state.detail.id + "/pdf");
            download(blob, state.detail.public_id + ".pdf");
        });
        const shot = document.getElementById("coordShot");
        if (shot) {
            fetch(shot.getAttribute("src"), { headers: { Authorization: "Bearer " + token() } }).then(function (response) { return response.blob(); }).then(function (blob) {
                shot.src = URL.createObjectURL(blob);
            });
        }
        const verify = document.getElementById("coordVerify");
        const reject = document.getElementById("coordReject");
        if (verify) verify.addEventListener("click", async function () {
            if (!confirm("Verify this payment after checking the receiving account?")) return;
            const fd = new FormData();
            fd.set("notes", document.getElementById("coordNotes").value);
            state.detail = await api("/api/yuga/coordinator/registrations/" + state.detail.id + "/verify", { method: "POST", body: fd });
            render();
        });
        if (reject) reject.addEventListener("click", async function () {
            const reason = prompt("Enter the rejection reason");
            if (!reason) return;
            const fd = new FormData();
            fd.set("reason", reason);
            fd.set("notes", document.getElementById("coordNotes").value);
            state.detail = await api("/api/yuga/coordinator/registrations/" + state.detail.id + "/reject", { method: "POST", body: fd });
            render();
        });
        async function markType(kind) {
            const fd = new FormData();
            fd.set("registration_type", kind);
            state.detail = await api("/api/yuga/coordinator/registrations/" + state.detail.id + "/type", { method: "POST", body: fd });
            render();
        }
        document.getElementById("coordMarkGenuine").addEventListener("click", function () { markType("genuine"); });
        document.getElementById("coordMarkTest").addEventListener("click", function () { markType("test"); });
        const deleteBtn = document.getElementById("coordDelete");
        if (deleteBtn) deleteBtn.addEventListener("click", function () { state.deleteOpen = true; render(); });
        const cancelDelete = document.getElementById("coordDeleteCancel");
        if (cancelDelete) cancelDelete.addEventListener("click", function () { state.deleteOpen = false; render(); });
        const deleteForm = document.getElementById("coordDeleteForm");
        if (deleteForm) deleteForm.addEventListener("submit", async function (event) {
            event.preventDefault();
            const fd = new FormData(deleteForm);
            if (String(fd.get("confirm_public_id") || "").trim() !== state.detail.public_id) {
                state.error = "Type the registration ID to confirm deletion";
                render();
                return;
            }
            if (String(fd.get("confirm_name") || "").trim() !== state.detail.student_name) {
                state.error = "Type the student name to confirm deletion";
                render();
                return;
            }
            if (!confirm("Permanently delete " + state.detail.public_id + " for " + state.detail.student_name + "?")) return;
            try {
                await api("/api/yuga/coordinator/registrations/" + state.detail.id + "/delete", { method: "POST", body: fd });
                state.detail = null;
                state.deleteOpen = false;
                state.tab = "registrations";
                render();
            } catch (err) {
                state.error = err.message;
                render();
            }
        });
    }

    function bindReports() {
        document.getElementById("coordFilters").addEventListener("submit", function (event) {
            event.preventDefault();
            state.filters = Object.fromEntries(new FormData(event.target).entries());
        });
        function query(extra) {
            return filterQuery(extra);
        }
        document.querySelectorAll("[data-xls]").forEach(function (button) {
            button.addEventListener("click", async function () {
                try {
                    const blob = await api("/api/yuga/coordinator/export.xlsx?" + query({ report: button.getAttribute("data-xls") }));
                    download(blob, "yuga-registrations.xlsx");
                } catch (err) { state.error = err.message; render(); }
            });
        });
        document.querySelectorAll("[data-pdf]").forEach(function (button) {
            button.addEventListener("click", async function () {
                try {
                    const blob = await api("/api/yuga/coordinator/export.pdf?" + query({ report: button.getAttribute("data-pdf") }));
                    download(blob, "yuga-report.pdf");
                } catch (err) { state.error = err.message; render(); }
            });
        });
    }

    async function boot() {
        if (!token()) { loginView(); return; }
        try {
            const me = await api("/api/yuga/coordinator/me");
            if (me.must_change_password) { passwordView(); return; }
            render();
        } catch (err) {
            sessionStorage.removeItem(TOKEN_KEY);
            loginView(err.message);
        }
    }
    boot();
})();
