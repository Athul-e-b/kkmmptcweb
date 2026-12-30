let yugaAdmin = null;
let yugaTab = "dashboard";
let yugaEdit = { kind: "", id: 0 };
let yugaRegs = [];

function yugaEsc(value) {
    return typeof escapeHTML === "function" ? escapeHTML(value || "") : String(value || "");
}

function yugaBadge(flag) {
    return Number(flag) === 1 ? '<span class="yuga-badge on">Published</span>' : '<span class="yuga-badge off">Draft</span>';
}

async function cmsLoadYuga() {
    const panel = document.getElementById("yugaAdmin");
    if (!panel) return;
    panel.innerHTML = '<p class="text-xs text-slate-500">Loading YUGA management…</p>';
    try {
        yugaAdmin = await apiCall("/api/admin/yuga");
        paintYugaAdmin();
    } catch (err) {
        panel.innerHTML = '<p class="yuga-admin-error">' + yugaEsc(err.message) + "</p>";
    }
}

function paintYugaAdmin() {
    const panel = document.getElementById("yugaAdmin");
    if (!panel || !yugaAdmin) return;
    const tabs = [
        ["dashboard", "Dashboard"], ["general", "General Settings"], ["hero", "Hero"], ["spot", "Spot Registration"], ["about", "About"],
        ["events", "Events"], ["schedule", "Schedule"], ["programme", "Inauguration"], ["departments", "Departments"],
        ["sponsors", "Sponsors"], ["coordinators", "Coordinators"], ["gallery", "Gallery"],
        ["invitation", "Invitation"], ["contact", "Contact"], ["appearance", "Appearance"],
        ["registrations", "Registrations"],
    ];
    panel.innerHTML = '<div class="yuga-admin-shell"><div class="yuga-admin-head"><div><p class="yuga-admin-kicker">Technical fest CMS</p><h2>YUGA Management</h2><p class="text-xs text-slate-500">Manage the public YUGA’27 page without editing source files.</p></div><div class="yuga-admin-actions"><a class="yuga-admin-quiet" href="yuga.html" target="_blank" rel="noopener">Preview Website</a></div></div><div class="yuga-admin-tabs" role="tablist">' +
        tabs.map(function (tab) { return '<button type="button" role="tab" data-yuga-tab="' + tab[0] + '" aria-selected="' + (yugaTab === tab[0] ? "true" : "false") + '">' + tab[1] + "</button>"; }).join("") +
        '</div><div id="yugaPane"></div></div>';
    panel.querySelectorAll("[data-yuga-tab]").forEach(function (button) {
        button.addEventListener("click", async function () {
            yugaTab = button.getAttribute("data-yuga-tab");
            yugaEdit = { kind: "", id: 0 };
            if (yugaTab === "registrations") {
                try { yugaRegs = await apiCall("/api/admin/yuga/registrations"); }
                catch (err) { yugaRegs = []; if (typeof toast === "function") toast(err.message, false); }
            }
            paintYugaAdmin();
        });
    });
    const pane = document.getElementById("yugaPane");
    const painters = {
        dashboard: yugaDashboardPane, general: yugaGeneralPane, hero: yugaHeroPane, spot: yugaSpotPane, about: yugaAboutPane,
        events: function () { return yugaListPane("events"); }, schedule: function () { return yugaListPane("schedule"); },
        programme: function () { return yugaListPane("programme"); }, departments: function () { return yugaListPane("departments"); },
        sponsors: function () { return yugaListPane("sponsors"); }, coordinators: function () { return yugaListPane("coordinators"); },
        gallery: function () { return yugaListPane("gallery"); }, invitation: yugaInvitationPane, contact: yugaContactPane,
        appearance: yugaAppearancePane, registrations: yugaRegistrationsPane,
    };
    pane.innerHTML = (painters[yugaTab] || yugaDashboardPane)();
    bindYugaPane(pane);
}

function yugaField(name, label, value, extra) {
    return '<label>' + label + '<input name="' + name + '" value="' + yugaEsc(value || "") + '" ' + (extra || "") + "></label>";
}
function yugaArea(name, label, value) {
    return '<label class="sm:col-span-2">' + label + '<textarea name="' + name + '" rows="4">' + yugaEsc(value || "") + "</textarea></label>";
}
function yugaSelect(name, label, value, options) {
    return '<label>' + label + '<select name="' + name + '">' + options.map(function (opt) {
        return '<option value="' + opt[0] + '"' + (String(value) === String(opt[0]) ? " selected" : "") + ">" + opt[1] + "</option>";
    }).join("") + "</select></label>";
}
function yugaFile(name, label, current) {
    return '<label>' + label + '<input type="file" name="' + name + '" accept=".jpg,.jpeg,.png,.webp,.mp4,.webm,.pdf">' +
        (current ? '<img class="yuga-admin-preview" src="' + yugaEsc(current) + '" alt="">' : "") + "</label>";
}

function yugaDashboardPane() {
    const s = yugaAdmin.stats || {};
    const settings = yugaAdmin.settings || {};
    return '<div class="yuga-admin-card"><p>' + yugaEsc(settings.fest_title || "YUGA") + " · " + yugaEsc(settings.event_date || "") + " · " + yugaBadge(settings.is_published) + "</p><p class='text-xs text-slate-500'>" + yugaEsc(settings.venue || "") + "</p></div>" +
        '<div class="yuga-admin-stats">' +
        [["Events", s.events], ["Published events", s.published_events], ["Schedule", s.schedule], ["Sponsors", s.sponsors], ["Coordinators", s.coordinators], ["Gallery", s.gallery]].map(function (item) {
            return '<div class="yuga-admin-stat"><span>' + item[0] + "</span><strong>" + (item[1] || 0) + "</strong></div>";
        }).join("") + "</div>" +
        '<div class="yuga-admin-card yuga-admin-actions">' +
        '<button type="button" class="yuga-admin-quiet" data-yuga-jump="hero">Edit Hero</button>' +
        '<button type="button" class="yuga-admin-quiet" data-yuga-jump="events">Manage Events</button>' +
        '<button type="button" class="yuga-admin-quiet" data-yuga-jump="schedule">Manage Schedule</button>' +
        '<button type="button" class="yuga-admin-quiet" data-yuga-jump="sponsors">Manage Sponsors</button>' +
        '<button type="button" class="yuga-admin-quiet" data-yuga-jump="gallery">Manage Gallery</button>' +
        '<button type="button" class="yuga-admin-save" id="yugaPublishBtn">' + (Number(settings.is_published) === 1 ? "Unpublish page" : "Publish Changes") + "</button></div>";
}

function yugaSettingsForm(fields, extra) {
    const s = yugaAdmin.settings || {};
    return '<form class="yuga-admin-card yuga-admin-grid" data-yuga-settings="1">' + fields.map(function (field) {
        if (field[2] === "area") return yugaArea(field[0], field[1], s[field[0]]);
        if (field[2] === "file") return yugaFile(field[0], field[1], s[field[3]]);
        if (field[2] === "check") return '<label><input type="checkbox" name="' + field[0] + '" value="1"' + (Number(s[field[0]]) === 1 ? " checked" : "") + "> " + field[1] + "</label>";
        if (field[2] === "time") return yugaField(field[0], field[1], s[field[0]], 'type="time"');
        return yugaField(field[0], field[1], s[field[0]]);
    }).join("") + (extra || "") + '<div class="yuga-admin-actions"><button class="yuga-admin-save" type="submit">Save</button></div></form>';
}

function yugaGeneralPane() {
    return yugaSettingsForm([
        ["fest_title", "Fest title"], ["tagline", "Tagline"], ["description", "Event description", "area"],
        ["event_date", "Event date"], ["start_time", "Starting time"], ["end_time", "Ending time"],
        ["venue", "Venue"], ["college_name", "College name"], ["contact_email", "Contact email"],
        ["page_title", "Browser page title"], ["meta_description", "Meta description", "area"],
        ["canonical_url", "Canonical URL"], ["og_image", "Social sharing image", "file", "og_image_url"],
        ["logo", "Event logo", "file", "logo_url"],
    ]);
}
function yugaHeroPane() {
    return yugaSettingsForm([
        ["hero_title", "Hero heading"], ["hero_subtitle", "Tagline"], ["hero_support", "Supporting text", "area"],
        ["hero_bg", "Background image", "file", "hero_bg_url"], ["hero_main", "Main image", "file", "hero_main_url"],
        ["hero_video", "Background video", "file", "hero_video_url"],
        ["countdown_visible", "Show countdown", "check"],
        ["explore_label", "Explore button label"], ["explore_url", "Explore button URL"],
        ["schedule_label", "Schedule button label"], ["schedule_url", "Schedule button URL"],
        ["register_label", "Register button label"], ["register_url", "Registration URL"],
        ["home_label", "College website button label"],
        ["allow_multi_event", "Allow multiple-event registration", "check"],
        ["registration_open", "Open online registration", "check"],
        ["screenshot_required", "Require payment screenshot", "check"],
        ["payment_account_info", "Official payment account information", "area"],
        ["payment_qr", "Official payment QR code", "file", "payment_qr_url"],
    ], '<label><input type="checkbox" name="remove_hero_bg" value="1"> Remove background image</label><label><input type="checkbox" name="remove_hero_video" value="1"> Remove background video</label><label><input type="checkbox" name="remove_payment_qr" value="1"> Remove payment QR</label>');
}
function yugaSpotPane() {
    return '<div class="yuga-admin-card"><h3>Spot Registration Time</h3><p class="text-xs text-slate-500">Show or hide the public spot registration time, and change the start and end times without editing source files.</p></div>' +
        yugaSettingsForm([
            ["spot_registration_visible", "Show spot registration time on the YUGA'27 page", "check"],
            ["spot_registration_start", "Starting time", "time"],
            ["spot_registration_end", "Ending time", "time"],
        ]);
}
function yugaAboutPane() {
    return yugaSettingsForm([
        ["about_heading", "Section heading"], ["about_text", "Description", "area"], ["about_extra", "Additional paragraphs", "area"],
        ["about_image", "About image", "file", "about_image_url"],
    ]) + yugaCollection("highlights", yugaAdmin.highlights || [], yugaHighlightForm);
}
function yugaInvitationPane() {
    return yugaSettingsForm([
        ["invitation_heading", "Invitation heading"], ["invitation_text", "Invitation text", "area"],
        ["principal_name", "Principal name"], ["principal_designation", "Principal designation"],
        ["invitation_visible", "Show invitation section", "check"],
        ["invitation_pdf", "Invitation PDF", "file", "invitation_pdf_url"],
    ], '<label><input type="checkbox" name="remove_invitation_pdf" value="1"> Remove attachment</label>');
}
function yugaContactPane() {
    return yugaSettingsForm([
        ["contact_email", "College email"], ["address", "Address", "area"], ["maps_url", "Google Maps link"],
        ["maps_embed", "Google Maps embed URL"], ["phone", "Phone"], ["whatsapp", "WhatsApp"],
        ["website_url", "College website"], ["youtube_url", "YouTube"], ["facebook_url", "Facebook"], ["instagram_url", "Instagram"],
    ]);
}
function yugaAppearancePane() {
    const config = (yugaAdmin.settings && yugaAdmin.settings.section_config) || {};
    const rows = Object.keys(config).map(function (key) {
        const item = config[key] || {};
        return '<div class="yuga-admin-card yuga-admin-grid"><strong>' + yugaEsc(item.label || key) + "</strong>" +
            yugaField("order_" + key, "Display order", item.order) +
            '<label><input type="checkbox" name="visible_' + key + '" value="1"' + (Number(item.visible) !== 0 ? " checked" : "") + "> Visible</label></div>";
    }).join("");
    return yugaSettingsForm([
        ["accent_purple", "Accent purple"], ["accent_cyan", "Accent cyan"], ["bg_color", "Background colour"],
        ["appearance_bg", "Background image", "file", "appearance_bg_url"], ["banner", "Banner image", "file", "banner_url"],
        ["footer_text", "Footer content", "area"], ["copyright_text", "Copyright"],
    ]) + '<form class="yuga-admin-card" id="yugaSectionForm"><h3>Section visibility and order</h3>' + rows + '<button class="yuga-admin-save" type="submit">Save sections</button></form>';
}

function yugaListPane(kind) {
    const forms = {
        events: yugaEventForm, schedule: yugaScheduleForm, programme: yugaProgrammeForm, departments: yugaDepartmentForm,
        sponsors: yugaSponsorForm, coordinators: yugaCoordinatorForm, gallery: yugaGalleryForm,
    };
    return yugaCollection(kind, yugaAdmin[kind] || [], forms[kind]);
}

function yugaCollection(kind, rows, formFn) {
    const editing = yugaEdit.kind === kind ? rows.find(function (row) { return row.id === yugaEdit.id; }) : null;
    return '<form class="yuga-admin-card yuga-admin-grid" data-yuga-kind="' + kind + '">' + formFn(editing) +
        '<div class="yuga-admin-actions"><button class="yuga-admin-save" type="submit">' + (editing ? "Save changes" : "Add") + "</button>" +
        (editing ? '<button type="button" class="yuga-admin-quiet" data-yuga-cancel="1">Cancel</button>' : "") + "</div></form>" +
        (rows.length ? rows.map(function (row) { return yugaItemCard(kind, row); }).join("") : '<p class="text-xs text-slate-500">No records yet.</p>');
}

function yugaItemCard(kind, row) {
    const title = row.title || row.name || "Item";
    const eventMeta = kind === "events"
        ? " · School " + (row.school_fee == null ? "TBA" : (Number(row.school_fee) === 0 ? "FREE" : ("Rs. " + row.school_fee))) +
          " · College " + (row.college_fee == null ? "TBA" : (Number(row.college_fee) === 0 ? "FREE" : ("Rs. " + row.college_fee))) +
          " · " + ((Number(row.school_fee) === 0 && Number(row.college_fee) === 0) ? "FREE" : "PAID") +
          " · " + (Number(row.is_active) === 1 ? "Active" : "Inactive") +
          " · " + (Number(row.registration_open) === 1 ? "Registration open" : "Registration closed")
        : "";
    return '<div class="yuga-admin-card yuga-admin-item"><div><strong>' + yugaEsc(title) + "</strong> " + yugaBadge(row.is_published) +
        '<p class="text-xs text-slate-500">Order ' + (row.display_order || 0) + (row.venue ? " · " + yugaEsc(row.venue) : "") + eventMeta + "</p></div>" +
        '<div class="yuga-admin-actions"><button type="button" class="yuga-admin-quiet" data-yuga-edit="' + kind + '" data-id="' + row.id + '">Edit</button>' +
        '<button type="button" class="yuga-admin-quiet" data-yuga-move="' + kind + '" data-id="' + row.id + '" data-dir="-1">Up</button>' +
        '<button type="button" class="yuga-admin-quiet" data-yuga-move="' + kind + '" data-id="' + row.id + '" data-dir="1">Down</button>' +
        '<button type="button" class="yuga-admin-danger" data-yuga-delete="' + kind + '" data-id="' + row.id + '">Delete</button></div></div>';
}

function yugaEventForm(row) {
    row = row || {};
    return yugaField("title", "Event title", row.title, "required") + yugaField("category", "Category", row.category) +
        yugaArea("short_description", "Short description", row.short_description) + yugaArea("details", "Detailed information", row.details) +
        yugaField("event_date", "Date", row.event_date) + yugaField("start_time", "Start time", row.start_time) + yugaField("end_time", "End time", row.end_time) +
        yugaField("venue", "Venue", row.venue) + yugaArea("participation", "Participation", row.participation) + yugaArea("rules", "Rules", row.rules) +
        yugaField("eligibility", "Eligibility", row.eligibility) + yugaField("team_size", "Team size", row.team_size) +
        yugaField("registration_url", "Registration URL", row.registration_url) + yugaField("contact_info", "Contact", row.contact_info) +
        yugaField("school_fee", "School fee (Rs., 0 = free)", row.school_fee == null ? "" : row.school_fee) +
        yugaField("college_fee", "College fee (Rs., 0 = free)", row.college_fee == null ? "" : row.college_fee) +
        '<p class="text-xs text-slate-500">Set both fees to 0 to mark the event as free. Any fee above 0 marks it as paid.</p>' +
        yugaSelect("registration_open", "Registration availability", row.registration_open == null ? 1 : row.registration_open, [["1", "Open"], ["0", "Closed"]]) +
        yugaField("display_order", "Display order", row.display_order || 0) + yugaSelect("is_published", "Publication", row.is_published || 0, [["0", "Draft"], ["1", "Published"]]) +
        yugaSelect("is_active", "Event status", row.is_active == null ? 1 : row.is_active, [["1", "Active"], ["0", "Inactive"]]) +
        yugaFile("image", "Event image", row.image_url);
}
function yugaScheduleForm(row) {
    row = row || {};
    return yugaField("title", "Programme name", row.title, "required") + yugaField("start_time", "Start time", row.start_time) +
        yugaField("end_time", "End time", row.end_time) + yugaField("venue", "Venue", row.venue) + yugaArea("description", "Description", row.description) +
        yugaField("display_order", "Display order", row.display_order || 0) + yugaSelect("is_published", "Publication", row.is_published || 0, [["0", "Draft"], ["1", "Published"]]);
}
function yugaProgrammeForm(row) {
    row = row || {};
    return yugaField("title", "Programme item", row.title, "required") + yugaField("speaker_name", "Speaker name", row.speaker_name) +
        yugaField("designation", "Designation", row.designation) + yugaField("timing", "Timing", row.timing) + yugaArea("description", "Description", row.description) +
        yugaSelect("is_felicitation", "Felicitation entry", row.is_felicitation || 0, [["0", "Main programme"], ["1", "Felicitation"]]) +
        yugaField("display_order", "Display order", row.display_order || 0) + yugaSelect("is_published", "Publication", row.is_published || 0, [["0", "Draft"], ["1", "Published"]]) +
        yugaFile("image", "Speaker photo", row.image_url);
}
function yugaDepartmentForm(row) {
    row = row || {};
    return yugaField("name", "Department name", row.name, "required") + yugaField("short_name", "Short name", row.short_name) +
        yugaArea("description", "Description", row.description) + yugaField("page_url", "Department page URL", row.page_url) +
        yugaField("display_order", "Display order", row.display_order || 0) + yugaSelect("is_published", "Publication", row.is_published == null ? 1 : row.is_published, [["0", "Draft"], ["1", "Published"]]) +
        yugaFile("image", "Department image", row.image_url);
}
function yugaSponsorForm(row) {
    row = row || {};
    return yugaField("name", "Sponsor name", row.name, "required") + yugaField("website_url", "Website URL", row.website_url) +
        yugaField("display_order", "Display order", row.display_order || 0) + yugaSelect("is_published", "Publication", row.is_published || 0, [["0", "Draft"], ["1", "Published"]]) +
        yugaFile("image", "Sponsor logo", row.logo_url);
}
function yugaCoordinatorForm(row) {
    row = row || {};
    return yugaField("name", "Name", row.name, "required") + yugaField("role", "Role", row.role) +
        yugaSelect("category", "Category", row.category || "staff", [["staff", "Staff Coordinator"], ["student", "Student Coordinator"], ["other", "Other Coordinator"]]) +
        yugaField("phone", "Phone", row.phone) + yugaField("email", "Email", row.email) +
        yugaField("display_order", "Display order", row.display_order || 0) + yugaSelect("is_published", "Publication", row.is_published || 0, [["0", "Draft"], ["1", "Published"]]) +
        yugaFile("image", "Profile image", row.photo_url);
}
function yugaGalleryForm(row) {
    row = row || {};
    return yugaField("title", "Image title", row.title) + yugaArea("description", "Description", row.description) +
        yugaSelect("category", "Category", row.category || "campus", [["campus", "Campus"], ["labs", "Labs"], ["events", "Events"], ["students", "Students"], ["activities", "Activities"], ["other", "Other"]]) +
        yugaField("alt_text", "Alt text", row.alt_text) + yugaField("display_order", "Display order", row.display_order || 0) +
        yugaSelect("is_published", "Publication", row.is_published || 0, [["0", "Draft"], ["1", "Published"]]) + yugaFile("image", "Image", row.image_url);
}
function yugaHighlightForm(row) {
    row = row || {};
    return yugaField("title", "Highlight title", row.title, "required") + yugaArea("description", "Description", row.description) +
        yugaField("icon", "Icon class", row.icon || "fa-bolt") + yugaField("display_order", "Display order", row.display_order || 0) +
        yugaSelect("is_published", "Publication", row.is_published == null ? 1 : row.is_published, [["0", "Draft"], ["1", "Published"]]);
}

function yugaRegistrationsPane() {
    const rows = yugaRegs || [];
    const verified = rows.filter(function (row) { return row.verified_paid; });
    return '<div class="yuga-admin-card"><h3>Verified paid registrations</h3><p class="text-xs text-slate-500">Coordinators cannot delete verified paid registrations. Use this administrator action only for exceptional cases. Type the registration ID and student name, then confirm.</p></div>' +
        (verified.length ? verified.map(function (row) {
            return '<form class="yuga-admin-card yuga-admin-grid" data-yuga-admin-delete="' + row.id + '">' +
                "<p><strong>" + yugaEsc(row.public_id) + "</strong> · " + yugaEsc(row.student_name) + " · Rs. " + yugaEsc(row.total_fee) + " · " + yugaEsc(row.payment_status) + "</p>" +
                yugaField("reason", "Deletion reason", "") +
                yugaField("confirm_public_id", "Type registration ID", "") +
                yugaField("confirm_name", "Type student name", "") +
                '<label><input type="checkbox" name="confirm_final" value="1" required> I confirm this verified paid registration should be permanently deleted.</label>' +
                '<div class="yuga-admin-actions"><button class="yuga-admin-save" type="submit">Delete verified paid registration</button></div></form>';
        }).join("") : '<div class="yuga-admin-card"><p class="text-xs text-slate-500">No verified paid registrations need administrator deletion.</p></div>');
}

function bindYugaPane(pane) {
    pane.querySelectorAll("[data-yuga-jump]").forEach(function (button) {
        button.addEventListener("click", function () { yugaTab = button.getAttribute("data-yuga-jump"); paintYugaAdmin(); });
    });
    const publish = document.getElementById("yugaPublishBtn");
    if (publish) publish.addEventListener("click", yugaTogglePublish);
    pane.querySelectorAll("form[data-yuga-settings]").forEach(function (form) {
        form.addEventListener("submit", function (event) { event.preventDefault(); yugaSaveSettings(form); });
    });
    const sectionForm = document.getElementById("yugaSectionForm");
    if (sectionForm) sectionForm.addEventListener("submit", function (event) { event.preventDefault(); yugaSaveSections(sectionForm); });
    pane.querySelectorAll("form[data-yuga-kind]").forEach(function (form) {
        form.addEventListener("submit", function (event) { event.preventDefault(); yugaSaveItem(form); });
    });
    pane.querySelectorAll("[data-yuga-edit]").forEach(function (button) {
        button.addEventListener("click", function () {
            yugaEdit = { kind: button.getAttribute("data-yuga-edit"), id: Number(button.getAttribute("data-id")) };
            paintYugaAdmin();
        });
    });
    pane.querySelectorAll("[data-yuga-cancel]").forEach(function (button) {
        button.addEventListener("click", function () { yugaEdit = { kind: "", id: 0 }; paintYugaAdmin(); });
    });
    pane.querySelectorAll("[data-yuga-delete]").forEach(function (button) {
        button.addEventListener("click", function () { yugaDeleteItem(button.getAttribute("data-yuga-delete"), Number(button.getAttribute("data-id"))); });
    });
    pane.querySelectorAll("[data-yuga-move]").forEach(function (button) {
        button.addEventListener("click", function () {
            yugaMoveItem(button.getAttribute("data-yuga-move"), Number(button.getAttribute("data-id")), Number(button.getAttribute("data-dir")));
        });
    });
    pane.querySelectorAll("form[data-yuga-admin-delete]").forEach(function (form) {
        form.addEventListener("submit", function (event) { event.preventDefault(); yugaAdminDeleteRegistration(form); });
    });
}

async function yugaAdminDeleteRegistration(form) {
    const id = form.getAttribute("data-yuga-admin-delete");
    const fd = new FormData(form);
    if (!fd.get("confirm_final")) {
        if (typeof toast === "function") toast("Confirm the deletion before continuing", false);
        return;
    }
    if (!confirm("Permanently delete verified paid registration " + (fd.get("confirm_public_id") || "") + "?")) return;
    try {
        await apiCall("/api/admin/yuga/registrations/" + id + "/delete", { method: "POST", body: fd });
        yugaRegs = await apiCall("/api/admin/yuga/registrations");
        paintYugaAdmin();
        if (typeof toast === "function") toast("Verified paid registration deleted");
    } catch (err) {
        if (typeof toast === "function") toast(err.message, false);
    }
}

async function yugaReload(message) {
    yugaAdmin = await apiCall("/api/admin/yuga");
    paintYugaAdmin();
    if (typeof toast === "function") toast(message || "Saved");
}

async function yugaSaveSettings(form) {
    const fd = new FormData(form);
    form.querySelectorAll('input[type="checkbox"]').forEach(function (box) {
        if (!box.checked) fd.set(box.name, "0");
    });
    try {
        await apiCall("/api/admin/yuga/settings", { method: "PATCH", body: fd });
        await yugaReload("YUGA settings saved");
    } catch (err) {
        if (typeof toast === "function") toast(err.message, false);
    }
}

async function yugaSaveSections(form) {
    const config = JSON.parse(JSON.stringify((yugaAdmin.settings && yugaAdmin.settings.section_config) || {}));
    Object.keys(config).forEach(function (key) {
        config[key].visible = form.querySelector('[name="visible_' + key + '"]').checked ? 1 : 0;
        config[key].order = Number(form.querySelector('[name="order_' + key + '"]').value || config[key].order || 0);
    });
    const fd = new FormData();
    fd.set("section_config", JSON.stringify(config));
    try {
        await apiCall("/api/admin/yuga/settings", { method: "PATCH", body: fd });
        await yugaReload("Section settings saved");
    } catch (err) {
        if (typeof toast === "function") toast(err.message, false);
    }
}

async function yugaTogglePublish() {
    const published = Number(yugaAdmin.settings.is_published) === 1;
    try {
        await apiCall(published ? "/api/admin/yuga/unpublish" : "/api/admin/yuga/publish", { method: "POST" });
        await yugaReload(published ? "YUGA page unpublished" : "YUGA page published");
    } catch (err) {
        if (typeof toast === "function") toast(err.message, false);
    }
}

async function yugaSaveItem(form) {
    const kind = form.getAttribute("data-yuga-kind");
    const fd = new FormData(form);
    const editing = yugaEdit.kind === kind && yugaEdit.id;
    const path = "/api/admin/yuga/" + kind + (editing ? "/" + yugaEdit.id : "");
    try {
        await apiCall(path, { method: editing ? "PATCH" : "POST", body: fd });
        yugaEdit = { kind: "", id: 0 };
        await yugaReload(editing ? "Updated" : "Added");
    } catch (err) {
        if (typeof toast === "function") toast(err.message, false);
    }
}

async function yugaDeleteItem(kind, id) {
    if (!confirm("Delete this record? This cannot be undone.")) return;
    try {
        await apiCall("/api/admin/yuga/" + kind + "/" + id, { method: "DELETE" });
        await yugaReload("Deleted");
    } catch (err) {
        if (typeof toast === "function") toast(err.message, false);
    }
}

async function yugaMoveItem(kind, id, dir) {
    const rows = (yugaAdmin[kind] || []).slice().sort(function (a, b) { return (a.display_order || 0) - (b.display_order || 0); });
    const index = rows.findIndex(function (row) { return row.id === id; });
    const next = index + dir;
    if (index < 0 || next < 0 || next >= rows.length) return;
    const swap = rows[index];
    rows[index] = rows[next];
    rows[next] = swap;
    const fd = new FormData();
    fd.set("ids", rows.map(function (row) { return row.id; }).join(","));
    try {
        await apiCall("/api/admin/yuga/reorder/" + kind, { method: "POST", body: fd });
        await yugaReload("Order updated");
    } catch (err) {
        if (typeof toast === "function") toast(err.message, false);
    }
}
