(function () {
    const SESSION_KEY = "yuga_reg_popup_closed";
    const TOKEN_KEY = "yuga_reg_access";
    const state = {
        config: null, step: 1, selected: [], education: "", form: {},
        registration: null, busy: false, error: "",
    };

    function esc(value) {
        return String(value == null ? "" : value).replace(/[&<>'"]/g, function (ch) {
            return ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", "'": "&#39;", '"': "&quot;" })[ch];
        });
    }
    function feeText(amount) {
        if (amount == null) return "To be announced";
        return Number(amount) === 0 ? "FREE" : ("Rs. " + amount);
    }
    function lock(on) {
        document.body.classList.toggle("yuga-reg-lock", !!on);
    }
    function overlay() { return document.getElementById("yugaRegOverlay"); }
    function popup() { return document.getElementById("yugaRegPopup"); }

    async function api(path, options) {
        const opts = options || {};
        const headers = Object.assign({}, opts.headers || {});
        const token = sessionStorage.getItem(TOKEN_KEY);
        if (token) headers["X-Yuga-Access-Token"] = token;
        const response = await fetch(path, Object.assign({}, opts, { headers: headers, cache: "no-store" }));
        const type = response.headers.get("content-type") || "";
        if (type.indexOf("application/pdf") !== -1) {
            if (!response.ok) throw new Error("PDF download failed");
            return response.blob();
        }
        const data = await response.json().catch(function () { return {}; });
        if (!response.ok) throw new Error(data.detail || "Request failed");
        return data;
    }

    function selectedEvents() {
        return (state.config.events || []).filter(function (item) { return state.selected.indexOf(item.id) !== -1; });
    }
    function totalFee() {
        if (!state.education) return 0;
        return selectedEvents().reduce(function (sum, item) {
            const fee = state.education === "School" ? item.school_fee : item.college_fee;
            return sum + (Number(fee) || 0);
        }, 0);
    }

    function closePopup() {
        const node = popup();
        if (!node) return;
        node.classList.remove("is-open");
        sessionStorage.setItem(SESSION_KEY, "1");
        if (!overlay().classList.contains("is-open")) lock(false);
    }
    function openPopup() {
        if (sessionStorage.getItem(SESSION_KEY) === "1") return;
        popup().classList.add("is-open");
        lock(true);
    }
    function closeWizard() {
        overlay().classList.remove("is-open");
        if (!popup().classList.contains("is-open")) lock(false);
    }
    async function openWizard(eventId) {
        closePopup();
        overlay().classList.add("is-open");
        lock(true);
        state.step = 1;
        state.selected = [];
        state.error = "";
        await loadConfig();
        const chosen = (state.config.events || []).find(function (item) {
            return item.id === Number(eventId || 0) && item.fees_configured && item.registration_open;
        });
        if (chosen) {
            state.selected = [chosen.id];
            state.step = 2;
        }
        paint();
    }

    async function loadConfig() {
        state.config = await api("/api/yuga/register/config");
    }

    function paint() {
        const body = document.getElementById("yugaRegBody");
        if (!state.config) {
            body.innerHTML = '<div class="yuga-reg-loading"><span class="yuga-reg-spin"></span> Loading registration…</div>';
            return;
        }
        if (!state.config.registration_open) {
            body.innerHTML = '<div class="yuga-reg-empty">YUGA\'27 registration is currently closed.</div>';
            return;
        }
        const steps = ["Choose Events", "Student Information", "Review", "Payment", "Confirmation"];
        let html = '<div class="yuga-reg-steps">' + steps.map(function (label, index) {
            return '<span class="' + (state.step === index + 1 ? "is-on" : "") + '">' + (index + 1) + ". " + label + "</span>";
        }).join("") + "</div>";
        if (state.error) html += '<p class="yuga-reg-error">' + esc(state.error) + "</p>";
        if (state.step === 1) html += stepEvents();
        if (state.step === 2) html += stepForm();
        if (state.step === 3) html += stepReview();
        if (state.step === 4) html += stepPay();
        if (state.step === 5) html += stepDone();
        body.innerHTML = html;
        bindStep();
    }

    function stepEvents() {
        const events = state.config.events || [];
        if (!events.length) return '<div class="yuga-reg-empty">No events are open for registration yet.</div>';
        return '<div class="yuga-reg-grid">' + events.map(function (item) {
            const selected = state.selected.indexOf(item.id) !== -1;
            const configured = item.fees_configured;
            const badge = !configured ? '<span class="yuga-reg-badge wait">FEES TO BE ANNOUNCED</span>'
                : (item.free_event ? '<span class="yuga-reg-badge free">FREE</span>' : '<span class="yuga-reg-badge paid">PAID EVENT</span>');
            return '<article class="yuga-reg-card' + (selected ? " is-selected" : "") + (item.free_event ? " is-free" : "") + '">' +
                (item.image_url ? '<img src="' + esc(item.image_url) + '" alt="' + esc(item.title) + '">' : "") +
                '<div class="body"><h3>' + esc(item.title) + "</h3>" + badge +
                "<p>" + esc(item.description) + "</p>" +
                "<p>School Fee: " + esc(feeText(item.school_fee)) + "</p>" +
                "<p>College Fee: " + esc(feeText(item.college_fee)) + "</p>" +
                '<button type="button" class="yuga-reg-btn" data-pick="' + item.id + '"' + (!configured || !item.registration_open ? " disabled" : "") + ">REGISTER NOW</button></div></article>";
        }).join("") + "</div>";
    }

    function field(name, label, value, type) {
        return '<label>' + label + '<input name="' + name + '" type="' + (type || "text") + '" value="' + esc(value || "") + '"><span class="yuga-reg-error" data-err="' + name + '"></span></label>';
    }
    function stepForm() {
        const f = state.form;
        const school = state.education === "School";
        const college = state.education === "College";
        const chosen = selectedEvents().map(function (item) { return esc(item.title); }).join(", ");
        return (chosen ? '<p class="yuga-reg-status">Selected event: <strong>' + chosen + "</strong></p>" : "") +
            '<form class="yuga-reg-form" id="yugaStudentForm">' +
            field("student_name", "Name of Student", f.student_name) +
            '<label>Education<select name="education"><option value="">Select</option><option value="School"' + (school ? " selected" : "") + '>School</option><option value="College"' + (college ? " selected" : "") + ">College</option></select><span class=\"yuga-reg-error\" data-err=\"education\"></span></label>" +
            (school || !state.education ? field("school_name", "Name of School", f.school_name) : "") +
            (school || !state.education ? field("standard", "Standard", f.standard) : "") +
            (college ? field("college_name", "Name of College", f.college_name) : "") +
            (college ? field("branch", "Branch", f.branch) : "") +
            field("email", "Email ID", f.email, "email") +
            field("phone", "Phone Number", f.phone, "tel") +
            '</form><div class="yuga-reg-actions"><button type="button" class="yuga-reg-btn-ghost" id="yugaRegBack">Back</button><button type="button" class="yuga-reg-btn" id="yugaRegNext">Continue</button></div>';
    }

    function stepReview() {
        const f = state.form;
        const rows = selectedEvents().map(function (item) {
            const fee = state.education === "School" ? item.school_fee : item.college_fee;
            return "<li>" + esc(item.title) + " · " + esc(state.education) + " · " + esc(feeText(fee)) + "</li>";
        }).join("");
        return '<div class="yuga-reg-review"><p><strong>' + esc(f.student_name) + "</strong></p><p>" + esc(state.education) + " · " +
            esc(state.education === "School" ? f.school_name : f.college_name) + " · " +
            esc(state.education === "School" ? f.standard : f.branch) + "</p><p>" + esc(f.email) + " · " + esc(f.phone) +
            "</p><ul>" + rows + "</ul><p><strong>Total registration fee: " + esc(feeText(totalFee())) + "</strong></p>" +
            extraEventsHtml() + "</div>" +
            '<div class="yuga-reg-actions"><button type="button" class="yuga-reg-btn-ghost" id="yugaRegBack">Back</button><button type="button" class="yuga-reg-btn" id="yugaRegSubmit">' +
            (state.busy ? "Submitting…" : (totalFee() > 0 ? "Continue to payment" : "Submit registration")) + "</button></div>";
    }

    function extraEventsHtml() {
        if (!state.config.allow_multi_event) return "";
        const extras = (state.config.events || []).filter(function (item) {
            return state.selected.indexOf(item.id) === -1 && item.fees_configured && item.registration_open;
        });
        const removable = selectedEvents().length > 1
            ? '<div class="yuga-reg-extra"><p>Selected events</p>' + selectedEvents().map(function (item) {
                return '<button type="button" class="yuga-reg-btn-ghost" data-remove="' + item.id + '">Remove ' + esc(item.title) + "</button>";
            }).join("") + "</div>"
            : "";
        if (!extras.length) return removable;
        return removable + '<div class="yuga-reg-extra"><p>Add another event</p>' + extras.map(function (item) {
            const fee = state.education === "School" ? item.school_fee : item.college_fee;
            return '<button type="button" class="yuga-reg-btn-ghost" data-add="' + item.id + '">Add ' + esc(item.title) + " · " + esc(feeText(fee)) + "</button>";
        }).join("") + "</div>";
    }

    function stepPay() {
        const reg = state.registration || {};
        const qr = state.config.payment_qr_available
            ? '<div class="yuga-reg-qr"><img src="/api/yuga/register/qr-image" alt="Official YUGA\'27 payment QR code"></div><p><a class="yuga-reg-btn-ghost" href="/api/yuga/register/qr-image" download="yuga-payment-qr.png">Save / download QR</a></p>'
            : '<div class="yuga-reg-empty">The official payment QR code has not been uploaded by the organisers yet. Keep your Registration ID and return after the QR is published.</div>';
        return '<div class="yuga-reg-pay"><p>Registration ID: <strong>' + esc(reg.public_id) + "</strong></p><p>Amount payable: <strong>" + esc(feeText(reg.total_fee)) + "</strong></p>" +
            qr +
            (state.config.payment_account_info ? "<p>" + esc(state.config.payment_account_info) + "</p>" : "") +
            "<ol><li>Scan the official QR code using a UPI application.</li><li>Pay the displayed registration amount.</li><li>Copy the UPI transaction reference/UTR.</li><li>Return to this page.</li><li>Enter the payment reference.</li><li>Optionally upload the payment screenshot if required.</li><li>Submit payment information for verification.</li></ol>" +
            '<form class="yuga-reg-form" id="yugaPayForm"><label>UPI transaction reference / UTR<input name="utr" required></label>' +
            '<label>Payment screenshot' + (state.config.screenshot_required ? " (required)" : " (optional)") + '<input name="screenshot" type="file" accept=".jpg,.jpeg,.png,.webp"></label></form>' +
            '<p class="yuga-reg-status">Payment stays pending until a coordinator verifies the credit. Submitting a UTR does not confirm payment.</p>' +
            '<div class="yuga-reg-actions"><button type="button" class="yuga-reg-btn" id="yugaPaySubmit">' + (state.busy ? "Submitting…" : "Submit payment information") + "</button></div></div>";
    }

    function stepDone() {
        const reg = state.registration || {};
        return '<div class="yuga-reg-done"><p>Registration ID</p><h2>' + esc(reg.public_id) + "</h2>" +
            "<p>Payment status: <strong>" + esc(reg.payment_status) + "</strong></p>" +
            "<p>Registration status: <strong>" + esc(reg.registration_status) + "</strong></p>" +
            (reg.rejection_reason ? "<p>Rejection reason: " + esc(reg.rejection_reason) + "</p>" : "") +
            '<p class="yuga-reg-status">Registration submission does not automatically prove payment. Paid registrations remain pending until verification. Free registrations do not require payment.</p>' +
            '<div class="yuga-reg-actions"><button type="button" class="yuga-reg-btn" id="yugaPdfBtn">DOWNLOAD REGISTRATION PDF</button>' +
            (reg.needs_payment ? '<button type="button" class="yuga-reg-btn-ghost" id="yugaPayAgain">Submit payment information</button>' : "") +
            '<button type="button" class="yuga-reg-btn-ghost" id="yugaStatusBtn">Refresh status</button></div></div>';
    }

    function bindStep() {
        document.querySelectorAll("[data-pick]").forEach(function (button) {
            button.addEventListener("click", function () {
                const id = Number(button.getAttribute("data-pick"));
                state.selected = [id];
                state.error = "";
                state.step = 2;
                paint();
            });
        });
        document.querySelectorAll("[data-add]").forEach(function (button) {
            button.addEventListener("click", function () {
                const id = Number(button.getAttribute("data-add"));
                if (state.config.allow_multi_event && state.selected.indexOf(id) === -1) state.selected.push(id);
                state.error = "";
                paint();
            });
        });
        document.querySelectorAll("[data-remove]").forEach(function (button) {
            button.addEventListener("click", function () {
                const id = Number(button.getAttribute("data-remove"));
                if (state.selected.length > 1) state.selected = state.selected.filter(function (item) { return item !== id; });
                state.error = "";
                paint();
            });
        });
        const next = document.getElementById("yugaRegNext");
        const back = document.getElementById("yugaRegBack");
        if (back) back.addEventListener("click", function () {
            state.step = state.step === 3 ? 2 : 1;
            state.error = "";
            paint();
        });
        if (next) next.addEventListener("click", onNext);
        const edu = document.querySelector('#yugaStudentForm [name="education"]');
        if (edu) edu.addEventListener("change", function () {
            collectForm();
            state.education = edu.value;
            paint();
        });
        const submit = document.getElementById("yugaRegSubmit");
        if (submit) submit.addEventListener("click", submitRegistration);
        const pay = document.getElementById("yugaPaySubmit");
        if (pay) pay.addEventListener("click", submitPayment);
        const pdf = document.getElementById("yugaPdfBtn");
        if (pdf) pdf.addEventListener("click", downloadPdf);
        const again = document.getElementById("yugaPayAgain");
        if (again) again.addEventListener("click", function () { state.step = 4; paint(); });
        const refresh = document.getElementById("yugaStatusBtn");
        if (refresh) refresh.addEventListener("click", refreshStatus);
    }

    function collectForm() {
        const form = document.getElementById("yugaStudentForm");
        if (!form) return;
        state.form = Object.fromEntries(new FormData(form).entries());
        state.education = state.form.education || "";
    }

    function onNext() {
        state.error = "";
        if (state.step === 2) {
            collectForm();
            if (!validateForm()) { paint(); restoreErrors(); return; }
            if (!state.selected.length) { state.error = "Select an event to continue."; state.step = 1; paint(); return; }
            state.step = 3; paint();
        }
    }

    function validateForm() {
        const f = state.form;
        const errors = {};
        if (!String(f.student_name || "").trim()) errors.student_name = "Student name is required";
        if (f.education !== "School" && f.education !== "College") errors.education = "Select School or College";
        if (f.education === "School" && !String(f.school_name || "").trim()) errors.school_name = "School name is required";
        if (f.education === "School" && !String(f.standard || "").trim()) errors.standard = "Standard is required";
        if (f.education === "College" && !String(f.college_name || "").trim()) errors.college_name = "College name is required";
        if (f.education === "College" && !String(f.branch || "").trim()) errors.branch = "Branch is required";
        if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(String(f.email || "").trim())) errors.email = "Enter a valid email address";
        const phone = String(f.phone || "").replace(/\D/g, "").replace(/^91/, "");
        if (!/^[6-9]\d{9}$/.test(phone)) errors.phone = "Enter a valid 10-digit mobile number";
        state.errors = errors;
        return !Object.keys(errors).length;
    }
    function restoreErrors() {
        Object.keys(state.errors || {}).forEach(function (key) {
            const node = document.querySelector('[data-err="' + key + '"]');
            if (node) node.textContent = state.errors[key];
        });
        Object.keys(state.form || {}).forEach(function (key) {
            const input = document.querySelector('#yugaStudentForm [name="' + key + '"]');
            if (input) input.value = state.form[key];
        });
    }

    async function submitRegistration() {
        if (state.busy) return;
        state.busy = true; state.error = ""; paint();
        const f = state.form;
        const fd = new FormData();
        fd.set("student_name", String(f.student_name || "").trim());
        fd.set("education", state.education);
        fd.set("institution_name", state.education === "School" ? f.school_name : f.college_name);
        fd.set("standard_or_branch", state.education === "School" ? f.standard : f.branch);
        fd.set("email", String(f.email || "").trim());
        fd.set("phone", String(f.phone || "").trim());
        fd.set("event_ids", state.selected.join(","));
        fd.set("idempotency_key", state.idempotency || (state.idempotency = String(Date.now()) + Math.random().toString(16).slice(2)));
        try {
            const data = await api("/api/yuga/register", { method: "POST", body: fd });
            sessionStorage.setItem(TOKEN_KEY, data.access_token);
            state.registration = data;
            state.step = data.needs_payment ? 4 : 5;
        } catch (err) {
            state.error = err.message || "Registration submission failed";
        }
        state.busy = false;
        paint();
    }

    async function submitPayment() {
        if (state.busy) return;
        const form = document.getElementById("yugaPayForm");
        const fd = new FormData(form);
        if (state.registration && state.registration.total_fee != null) fd.set("amount", String(state.registration.total_fee));
        state.busy = true; paint();
        try {
            state.registration = await api("/api/yuga/register/payment", { method: "POST", body: fd });
            state.step = 5;
        } catch (err) {
            state.error = err.message || "Payment reference submission failed";
        }
        state.busy = false;
        paint();
    }

    async function downloadPdf() {
        try {
            const blob = await api("/api/yuga/register/pdf");
            const url = URL.createObjectURL(blob);
            const link = document.createElement("a");
            link.href = url;
            link.download = ((state.registration && state.registration.public_id) || "YUGA-registration") + ".pdf";
            link.click();
            URL.revokeObjectURL(url);
        } catch (err) {
            state.error = err.message || "PDF generation failure";
            paint();
        }
    }

    async function refreshStatus() {
        try {
            state.registration = await api("/api/yuga/register/status");
            paint();
        } catch (err) {
            state.error = err.message;
            paint();
        }
    }

    function bindChrome() {
        document.querySelectorAll("[data-yuga-register]").forEach(function (button) {
            if (button.getAttribute("data-yuga-bound") === "1") return;
            button.setAttribute("data-yuga-bound", "1");
            button.addEventListener("click", function (event) {
                event.preventDefault();
                openWizard(button.getAttribute("data-yuga-event"));
            });
        });
        document.getElementById("yugaRegPopupClose").addEventListener("click", closePopup);
        document.getElementById("yugaRegClose").addEventListener("click", closeWizard);
        document.getElementById("yugaRegPopupGo").addEventListener("click", function () { openWizard(); });
        document.addEventListener("keydown", function (event) {
            if (event.key !== "Escape") return;
            if (overlay().classList.contains("is-open")) closeWizard();
            else if (popup().classList.contains("is-open")) closePopup();
        });
    }

    window.YugaRegister = { open: openWizard, refreshButtons: bindChrome };
    document.addEventListener("DOMContentLoaded", function () {
        bindChrome();
        openPopup();
        if (sessionStorage.getItem(TOKEN_KEY)) {
            refreshStatus().then(function () {
                if (state.registration) {
                    overlay().classList.add("is-open");
                    lock(true);
                    state.step = state.registration.needs_payment && !state.registration.payment_submitted ? 4 : 5;
                    loadConfig().then(paint);
                }
            }).catch(function () { /* no stored registration */ });
        }
    });
})();
