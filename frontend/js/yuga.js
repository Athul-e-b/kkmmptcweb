(function () {
    const state = { data: null, timer: null };

    function esc(value) {
        return String(value == null ? "" : value).replace(/[&<>'"]/g, function (ch) {
            return ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", "'": "&#39;", '"': "&quot;" })[ch];
        });
    }

    function text(value) {
        return String(value || "").trim();
    }

    function lines(value) {
        return text(value).split(/\n+/).map(function (line) { return line.trim(); }).filter(Boolean);
    }

    function safeUrl(url, allowHash) {
        const value = text(url);
        if (!value) return "";
        if (allowHash && value.charAt(0) === "#") return value;
        if (value.charAt(0) === "/" && value.charAt(1) !== "/") return value;
        try {
            const parsed = new URL(value, window.location.origin);
            if (["http:", "https:", "mailto:", "tel:"].indexOf(parsed.protocol) !== -1) return parsed.href;
        } catch (err) { /* ignore */ }
        return "";
    }

    function digits(phone) {
        return String(phone || "").replace(/\D/g, "");
    }

    function formatTime(value) {
        const raw = text(value);
        if (!raw) return "";
        const match = raw.match(/^(\d{1,2}):(\d{2})$/);
        if (!match) return raw;
        let hour = Number(match[1]);
        const suffix = hour >= 12 ? "PM" : "AM";
        hour = hour % 12 || 12;
        return hour + ":" + match[2] + " " + suffix;
    }

    function formatRange(start, end) {
        const a = formatTime(start);
        const b = formatTime(end);
        if (a && b) return a + " – " + b;
        return a || b;
    }

    function formatDate(value) {
        const raw = text(value);
        if (!/^\d{4}-\d{2}-\d{2}$/.test(raw)) return raw;
        const date = new Date(raw + "T00:00:00+05:30");
        return date.toLocaleDateString("en-IN", { day: "numeric", month: "long", year: "numeric" });
    }

    function setMeta(selector, attr, value) {
        const node = document.querySelector(selector);
        if (node && value) node.setAttribute(attr, value);
    }

    function applyTheme(settings) {
        const root = document.documentElement;
        if (settings.bg_color) root.style.setProperty("--yuga-bg", settings.bg_color);
        if (settings.accent_purple) root.style.setProperty("--yuga-purple", settings.accent_purple);
        if (settings.accent_cyan) root.style.setProperty("--yuga-cyan", settings.accent_cyan);
    }

    function applySeo(settings) {
        if (settings.page_title) document.title = settings.page_title;
        setMeta('meta[name="description"]', "content", settings.meta_description);
        setMeta('meta[property="og:title"]', "content", settings.page_title);
        setMeta('meta[property="og:description"]', "content", settings.meta_description);
        setMeta('link[rel="canonical"]', "href", settings.canonical_url);
        setMeta('meta[property="og:url"]', "content", settings.canonical_url);
        if (settings.og_image_url) {
            const image = settings.og_image_url.indexOf("http") === 0 ? settings.og_image_url : (window.location.origin + settings.og_image_url);
            setMeta('meta[property="og:image"]', "content", image);
        }
    }

    function sectionVisible(settings, key) {
        const config = settings.section_config || {};
        const item = config[key];
        if (!item) return true;
        return Number(item.visible) !== 0;
    }

    function applySections(settings) {
        const config = settings.section_config || {};
        const main = document.getElementById("main");
        const sections = Array.prototype.slice.call(document.querySelectorAll("[data-section]"));
        sections.sort(function (a, b) {
            const ao = (config[a.getAttribute("data-section")] || {}).order || 99;
            const bo = (config[b.getAttribute("data-section")] || {}).order || 99;
            return ao - bo;
        });
        sections.forEach(function (section) {
            const key = section.getAttribute("data-section");
            const visible = sectionVisible(settings, key);
            section.hidden = !visible;
            if (visible) main.appendChild(section);
        });
    }

    function prose(value) {
        const items = lines(value);
        if (!items.length) return "";
        return items.map(function (line) { return "<p>" + esc(line) + "</p>"; }).join("");
    }

    function empty(message) {
        return '<p class="yuga-empty">' + esc(message) + "</p>";
    }

    function renderSpotRegistration(settings) {
        const section = document.getElementById("spotRegistration");
        const timeNode = document.getElementById("spotRegistrationTime");
        if (!section || !timeNode) return;
        const visible = Number(settings.spot_registration_visible) === 1;
        const range = formatRange(settings.spot_registration_start, settings.spot_registration_end);
        if (!visible || !range) {
            section.hidden = true;
            timeNode.textContent = "";
            return;
        }
        timeNode.textContent = range;
        section.hidden = false;
    }

    function renderHero(settings) {
        document.getElementById("navTitle").textContent = settings.fest_title || "YUGA'27";
        document.getElementById("navTag").textContent = settings.tagline || "";
        document.getElementById("heroCollege").textContent = settings.college_name || "";
        document.getElementById("heroTitle").textContent = settings.hero_title || settings.fest_title || "YUGA'27";
        document.getElementById("heroSubtitle").textContent = settings.hero_subtitle || settings.tagline || "";
        document.getElementById("heroSupport").textContent = settings.hero_support || "";
        if (settings.logo_url) document.getElementById("yugaLogo").src = settings.logo_url;
        const media = document.getElementById("heroMedia");
        if (settings.hero_video_url) {
            media.innerHTML = '<video autoplay muted loop playsinline poster="' + esc(settings.hero_bg_url || "") + '"><source src="' + esc(settings.hero_video_url) + '"></video>';
        } else if (settings.hero_bg_url) {
            media.innerHTML = '<img src="' + esc(settings.hero_bg_url) + '" alt="' + esc((settings.fest_title || "YUGA") + " technology festival atmosphere") + '">';
        }
        const meta = [];
        if (settings.event_date) meta.push("<li><i class='fa-regular fa-calendar'></i> " + esc(formatDate(settings.event_date)) + "</li>");
        const time = formatRange(settings.start_time, settings.end_time);
        if (time) meta.push("<li><i class='fa-regular fa-clock'></i> " + esc(time) + "</li>");
        if (settings.venue) meta.push("<li><i class='fa-solid fa-location-dot'></i> " + esc(settings.venue) + "</li>");
        document.getElementById("heroMeta").innerHTML = meta.join("");
        const actions = [];
        const explore = safeUrl(settings.explore_url, true) || "#events";
        const schedule = safeUrl(settings.schedule_url, true) || "#schedule";
        actions.push('<a class="yuga-btn" href="' + esc(explore) + '">' + esc(settings.explore_label || "Explore Events") + "</a>");
        actions.push('<a class="yuga-btn-ghost" href="' + esc(schedule) + '">' + esc(settings.schedule_label || "View Schedule") + "</a>");
        actions.push('<button type="button" class="yuga-reg-btn" data-yuga-register><i class="fa-solid fa-ticket"></i> REGISTER NOW</button>');
        actions.push('<a class="yuga-btn-ghost" href="index.html">' + esc(settings.home_label || "College Website") + "</a>");
        document.getElementById("heroActions").innerHTML = actions.join("");
        startCountdown(settings);
    }

    function eventStamp(settings, timeValue) {
        const date = text(settings.event_date);
        const time = text(timeValue) || "00:00";
        if (!/^\d{4}-\d{2}-\d{2}$/.test(date)) return null;
        const stamp = Date.parse(date + "T" + (time.length === 5 ? time : "00:00") + ":00+05:30");
        return Number.isNaN(stamp) ? null : stamp;
    }

    function startCountdown(settings) {
        const box = document.getElementById("yugaCountdown");
        const note = document.getElementById("countdownNote");
        if (state.timer) clearInterval(state.timer);
        if (Number(settings.countdown_visible) === 0) {
            box.hidden = true;
            note.hidden = true;
            return;
        }
        const start = eventStamp(settings, settings.start_time);
        const end = eventStamp(settings, settings.end_time) || start;
        if (!start) {
            box.hidden = true;
            note.hidden = true;
            return;
        }
        function tick() {
            const now = Date.now();
            if (now >= end) {
                box.hidden = true;
                note.hidden = false;
                note.textContent = "YUGA'27 has concluded. Thank you for being part of the fest.";
                return;
            }
            if (now >= start) {
                box.hidden = true;
                note.hidden = false;
                note.textContent = "YUGA'27 is underway today.";
                return;
            }
            const diff = Math.max(0, start - now);
            const days = Math.floor(diff / 86400000);
            const hours = Math.floor((diff % 86400000) / 3600000);
            const mins = Math.floor((diff % 3600000) / 60000);
            const secs = Math.floor((diff % 60000) / 1000);
            document.getElementById("cdDays").textContent = String(days).padStart(2, "0");
            document.getElementById("cdHours").textContent = String(hours).padStart(2, "0");
            document.getElementById("cdMins").textContent = String(mins).padStart(2, "0");
            document.getElementById("cdSecs").textContent = String(secs).padStart(2, "0");
            box.hidden = false;
            note.hidden = true;
        }
        tick();
        state.timer = setInterval(tick, 1000);
    }

    function renderAbout(data) {
        const settings = data.settings;
        document.getElementById("aboutHeading").textContent = settings.about_heading || "WHAT'S IN YUGA'27?";
        document.getElementById("aboutText").innerHTML = prose(settings.about_text) + prose(settings.about_extra);
        document.getElementById("aboutHighlights").innerHTML = (data.highlights || []).map(function (item) {
            return '<article class="yuga-highlight yuga-card"><i class="fa-solid ' + esc(item.icon || "fa-bolt") + '"></i><h3>' + esc(item.title) + "</h3><p>" + esc(item.description || "") + "</p></article>";
        }).join("");
        const figure = document.getElementById("aboutFigure");
        if (settings.about_image_url) {
            figure.innerHTML = '<img src="' + esc(settings.about_image_url) + '" alt="Technology and engineering practice related to YUGA" loading="lazy">';
        } else {
            figure.innerHTML = "";
        }
    }

    function eventMeta(item) {
        const bits = [];
        if (item.category) bits.push(item.category);
        const time = formatRange(item.start_time, item.end_time);
        if (time) bits.push(time);
        if (item.venue) bits.push(item.venue);
        return bits.join(" · ");
    }

    function renderEvents(events) {
        const grid = document.getElementById("eventGrid");
        if (!events.length) {
            grid.innerHTML = empty("Event details will appear here once they are published.");
            return;
        }
        grid.innerHTML = events.map(function (item) {
            const image = item.image_url
                ? '<img src="' + esc(item.image_url) + '" alt="' + esc(item.title) + ' illustration" loading="lazy">'
                : "";
            return '<article class="yuga-card">' + image + '<div class="yuga-card-body"><p class="yuga-kicker">' + esc(item.category || "Event") + "</p><h3>" + esc(item.title) + "</h3><p>" + esc(item.short_description || "") + "</p><p>" + esc(eventMeta(item)) + '</p><div class="yuga-card-actions"><button type="button" class="yuga-btn" data-event="' + item.id + '">View Details</button><button type="button" class="yuga-reg-btn" data-yuga-register data-yuga-event="' + item.id + '">REGISTER NOW</button></div></div></article>';
        }).join("");
        grid.querySelectorAll("[data-event]").forEach(function (button) {
            button.addEventListener("click", function () { openEvent(Number(button.getAttribute("data-event"))); });
        });
    }

    function detailRow(label, value) {
        if (!text(value)) return "";
        return "<p><strong>" + esc(label) + ":</strong> " + esc(value) + "</p>";
    }

    function openEvent(id) {
        const item = (state.data.events || []).find(function (row) { return row.id === id; });
        if (!item) return;
        const dialog = document.getElementById("eventDialog");
        const register = safeUrl(item.registration_url);
        document.getElementById("eventDialogBody").innerHTML =
            (item.image_url ? '<img src="' + esc(item.image_url) + '" alt="' + esc(item.title) + '">' : "") +
            '<p class="yuga-kicker">' + esc(item.category || "Event") + "</p>" +
            '<h2 id="eventDialogTitle">' + esc(item.title) + "</h2>" +
            prose(item.details || item.short_description) +
            detailRow("Date", formatDate(item.event_date)) +
            detailRow("Time", formatRange(item.start_time, item.end_time)) +
            detailRow("Venue", item.venue) +
            detailRow("Participation", item.participation) +
            detailRow("Eligibility", item.eligibility) +
            detailRow("Team size", item.team_size) +
            (text(item.rules) ? "<h3>Rules and guidelines</h3>" + prose(item.rules) : "") +
            detailRow("Contact", item.contact_info) +
            '<p><button type="button" class="yuga-reg-btn" data-yuga-register data-yuga-event="' + item.id + '">REGISTER NOW</button></p>' +
            (register ? '<p><a class="yuga-btn" href="' + esc(register) + '" target="_blank" rel="noopener noreferrer">Register</a></p>' : "");
        if (typeof dialog.showModal === "function") dialog.showModal();
    }

    function renderSchedule(rows) {
        const list = document.getElementById("scheduleList");
        if (!rows.length) {
            list.innerHTML = empty("The event timeline will be published here.");
            return;
        }
        list.innerHTML = rows.map(function (item) {
            return "<li><span class='yuga-time'>" + esc(formatRange(item.start_time, item.end_time) || formatTime(item.start_time)) + "</span><div><strong>" + esc(item.title) + "</strong>" +
                (item.venue ? "<p>" + esc(item.venue) + "</p>" : "") +
                (item.description ? "<p>" + esc(item.description) + "</p>" : "") +
                "</div></li>";
        }).join("");
    }

    function renderProgramme(rows) {
        const main = rows.filter(function (item) { return !Number(item.is_felicitation); });
        const extra = rows.filter(function (item) { return Number(item.is_felicitation); });
        const list = document.getElementById("programmeList");
        if (!main.length) list.innerHTML = empty("The inauguration programme will be published here.");
        else {
            list.innerHTML = main.map(function (item) {
                return "<li>" + (item.timing ? "<span class='yuga-time'>" + esc(item.timing) + "</span>" : "<span class='yuga-time'>" + esc(item.title) + "</span>") +
                    "<div>" + (item.timing ? "<strong>" + esc(item.title) + "</strong>" : "") +
                    (item.speaker_name ? "<p>" + esc(item.speaker_name) + "</p>" : "") +
                    (item.designation ? "<p>" + esc(item.designation) + "</p>" : "") +
                    (item.description ? "<p>" + esc(item.description) + "</p>" : "") +
                    (item.image_url ? '<img src="' + esc(item.image_url) + '" alt="' + esc(item.speaker_name || item.title) + '" loading="lazy" style="width:72px;height:72px;object-fit:cover;border-radius:50%;margin-top:0.5rem">' : "") +
                    "</div></li>";
            }).join("");
        }
        const box = document.getElementById("felicitationBox");
        const felicitationItem = main.find(function (item) { return /felicitation/i.test(item.title || ""); });
        if (!extra.length && !(felicitationItem && text(felicitationItem.description))) {
            box.hidden = true;
            return;
        }
        box.hidden = false;
        document.getElementById("felicitationList").innerHTML = extra.length
            ? extra.map(function (item) {
                return "<p><strong>" + esc(item.speaker_name || item.title) + "</strong>" + (item.designation ? " — " + esc(item.designation) : "") + "</p>";
            }).join("")
            : prose(felicitationItem.description);
    }

    function renderDepartments(rows) {
        const grid = document.getElementById("deptGrid");
        if (!rows.length) {
            grid.innerHTML = empty("Academic programme cards will appear here.");
            return;
        }
        grid.innerHTML = rows.map(function (item) {
            const href = safeUrl(item.page_url, true);
            const inner = (item.image_url ? '<img src="' + esc(item.image_url) + '" alt="' + esc(item.name) + '" loading="lazy">' : "") +
                '<div class="yuga-dept-body"><p class="yuga-kicker">' + esc(item.short_name || "") + "</p><h3>" + esc(item.name) + "</h3><p>" + esc(item.description || "") + "</p></div>";
            return href ? '<a class="yuga-card yuga-dept" href="' + esc(href) + '">' + inner + "</a>" : '<article class="yuga-card yuga-dept">' + inner + "</article>";
        }).join("");
    }

    function renderGallery(rows) {
        const grid = document.getElementById("galleryGrid");
        if (!rows.length) {
            grid.innerHTML = empty("Campus photographs will appear here when they are published.");
            return;
        }
        grid.innerHTML = rows.map(function (item) {
            const alt = item.alt_text || item.title || "Campus photograph";
            return '<figure><button type="button" aria-label="View ' + esc(alt) + '" data-src="' + esc(item.image_url) + '" data-alt="' + esc(alt) + '" data-caption="' + esc(item.title || item.description || "") + '"><img src="' + esc(item.image_url) + '" alt="' + esc(alt) + '" loading="lazy"></button></figure>';
        }).join("");
        grid.querySelectorAll("button").forEach(function (button) {
            button.addEventListener("click", function () {
                const dialog = document.getElementById("galleryDialog");
                document.getElementById("galleryDialogImg").src = button.getAttribute("data-src");
                document.getElementById("galleryDialogImg").alt = button.getAttribute("data-alt");
                document.getElementById("galleryDialogCap").textContent = button.getAttribute("data-caption") || "";
                if (typeof dialog.showModal === "function") dialog.showModal();
            });
        });
    }

    function renderSponsors(rows) {
        const grid = document.getElementById("sponsorGrid");
        if (!rows.length) {
            document.getElementById("sponsors").hidden = true;
            return;
        }
        grid.innerHTML = rows.map(function (item) {
            const logo = item.logo_url ? '<img src="' + esc(item.logo_url) + '" alt="' + esc(item.name) + ' logo" loading="lazy">' : "";
            const body = logo + "<strong>" + esc(item.name) + "</strong>";
            const href = safeUrl(item.website_url);
            return href ? '<a class="yuga-sponsor" href="' + esc(href) + '" target="_blank" rel="noopener noreferrer">' + body + "</a>" : '<div class="yuga-sponsor">' + body + "</div>";
        }).join("");
    }

    function personCard(item) {
        const phone = digits(item.phone);
        const photo = item.photo_url
            ? '<img src="' + esc(item.photo_url) + '" alt="' + esc(item.name) + '" loading="lazy" style="width:100%;height:180px;object-fit:cover">'
            : "";
        const actions = [];
        if (phone) {
            actions.push('<a class="yuga-btn-ghost" href="tel:+91' + esc(phone.slice(-10)) + '">Call</a>');
            actions.push('<a class="yuga-btn-ghost" href="https://wa.me/91' + esc(phone.slice(-10)) + '" target="_blank" rel="noopener noreferrer">WhatsApp</a>');
        }
        if (item.email) actions.push('<a class="yuga-btn-ghost" href="mailto:' + esc(item.email) + '">Email</a>');
        return '<article class="yuga-person">' + photo + '<div class="yuga-person-body"><h3>' + esc(item.name) + "</h3><p>" + esc(item.role || "") + "</p>" +
            (item.phone ? "<p>" + esc(item.phone) + "</p>" : "") +
            '<div class="yuga-card-actions">' + actions.join("") + "</div></div></article>";
    }

    function renderCoordinators(rows) {
        const box = document.getElementById("coordGroups");
        if (!rows.length) {
            box.innerHTML = empty("Coordinator details will appear here.");
            return;
        }
        const groups = [
            ["staff", "Staff Coordinators"],
            ["student", "Student Coordinators"],
            ["other", "Coordinators"],
        ];
        box.innerHTML = groups.map(function (pair) {
            const items = rows.filter(function (item) { return item.category === pair[0]; });
            if (!items.length) return "";
            return "<h3>" + pair[1] + '</h3><div class="yuga-people">' + items.map(personCard).join("") + "</div>";
        }).join("");
    }

    function renderInvitation(data) {
        const settings = data.settings;
        const card = document.getElementById("inviteCard");
        if (Number(settings.invitation_visible) === 0) {
            document.getElementById("invitation").hidden = true;
            return;
        }
        const staff = (data.coordinators || []).filter(function (item) { return item.category === "staff"; }).map(function (item) { return item.name; });
        const students = (data.coordinators || []).filter(function (item) { return item.category === "student"; }).map(function (item) { return item.name; });
        const pdf = safeUrl(settings.invitation_pdf_url);
        card.innerHTML = '<p class="yuga-kicker">Official invitation</p><h2>' + esc(settings.invitation_heading || "Official Invitation") + "</h2>" +
            "<p><strong>" + esc(settings.fest_title || "") + "</strong> · " + esc(settings.tagline || "") + "</p>" +
            "<p>" + esc(formatDate(settings.event_date)) + (formatRange(settings.start_time, settings.end_time) ? " · " + esc(formatRange(settings.start_time, settings.end_time)) : "") + "</p>" +
            "<p>" + esc(settings.college_name || "") + "</p>" +
            prose(settings.invitation_text) +
            (settings.principal_name ? "<p><strong>" + esc(settings.principal_name) + "</strong><br>" + esc(settings.principal_designation || "") + "</p>" : "") +
            (staff.length ? "<p>Staff Coordinators: " + esc(staff.join(", ")) + "</p>" : "") +
            (students.length ? "<p>Student Coordinators: " + esc(students.join(", ")) + "</p>" : "") +
            (pdf ? '<p><a class="yuga-btn" href="' + esc(pdf) + '" target="_blank" rel="noopener noreferrer">Download invitation PDF</a></p>' : "");
    }

    function renderContact(data) {
        const settings = data.settings;
        const phones = (data.coordinators || []).filter(function (item) { return item.phone; });
        const social = [];
        [["website_url", "College website"], ["youtube_url", "YouTube"], ["facebook_url", "Facebook"], ["instagram_url", "Instagram"]].forEach(function (pair) {
            const href = safeUrl(settings[pair[0]]);
            if (href) social.push('<a href="' + esc(href) + '" target="_blank" rel="noopener noreferrer">' + pair[1] + "</a>");
        });
        document.getElementById("contactBlock").innerHTML =
            (settings.address ? "<p>" + esc(settings.address) + "</p>" : "") +
            (settings.contact_email ? '<p><a href="mailto:' + esc(settings.contact_email) + '">' + esc(settings.contact_email) + "</a></p>" : "") +
            phones.map(function (item) { return "<p>" + esc(item.name) + " · " + esc(item.phone) + "</p>"; }).join("") +
            (social.length ? "<p>" + social.join(" · ") + "</p>" : "");
        const map = document.getElementById("mapBlock");
        const embed = text(settings.maps_embed);
        const maps = safeUrl(settings.maps_url);
        if (embed) map.innerHTML = '<iframe title="College location" src="' + esc(embed) + '" loading="lazy" referrerpolicy="no-referrer-when-downgrade"></iframe>';
        else if (maps) map.innerHTML = '<p><a class="yuga-btn" href="' + esc(maps) + '" target="_blank" rel="noopener noreferrer">Open in Google Maps</a></p>';
        else map.innerHTML = "";
    }

    function renderFooter(data) {
        const settings = data.settings;
        const links = ["#about", "#events", "#schedule", "#campus", "#contact"].map(function (href) {
            return '<a href="' + href + '">' + href.replace("#", "") + "</a>";
        }).join(" · ");
        document.getElementById("yugaFooter").innerHTML = '<div class="yuga-wrap"><p class="yuga-kicker">' + esc(settings.fest_title || "YUGA'27") + "</p><h2>" + esc(settings.footer_text || settings.tagline || "") + "</h2><p>" + esc(settings.college_name || "") + "</p><p>" + esc(formatDate(settings.event_date)) + "</p><p>" + links + ' · <a href="index.html">College website</a></p>' +
            (settings.contact_email ? "<p>" + esc(settings.contact_email) + "</p>" : "") +
            "<p>" + esc(settings.copyright_text || "") + "</p></div>";
    }

    function hideEmptyOptional(data) {
        if (!(data.sponsors || []).length) document.getElementById("sponsors").hidden = true;
        if (!(data.gallery || []).length) document.getElementById("campus").hidden = true;
    }

    function reveal() {
        document.querySelectorAll(".yuga-section, .yuga-hero, .yuga-spot").forEach(function (node) {
            node.classList.add("reveal", "is-in");
        });
    }

    function bindChrome() {
        const btn = document.getElementById("yugaMenuBtn");
        const menu = document.getElementById("yugaMobileNav");
        btn.addEventListener("click", function () {
            const open = menu.hasAttribute("hidden");
            menu.toggleAttribute("hidden", !open);
            btn.setAttribute("aria-expanded", open ? "true" : "false");
        });
        menu.querySelectorAll("a").forEach(function (link) {
            link.addEventListener("click", function () {
                menu.hidden = true;
                btn.setAttribute("aria-expanded", "false");
            });
        });
        document.getElementById("eventDialog").addEventListener("click", function (event) {
            if (event.target === event.currentTarget) event.currentTarget.close();
        });
    }

    async function boot() {
        bindChrome();
        const status = document.getElementById("yugaStatus");
        try {
            const response = await fetch("/api/yuga", { cache: "no-store" });
            if (!response.ok) throw new Error("Could not load YUGA");
            const data = await response.json();
            if (!data.published) {
                status.hidden = false;
                status.textContent = "YUGA'27 details will be published here soon.";
                document.querySelectorAll("[data-section]").forEach(function (section) { section.hidden = true; });
                return;
            }
            state.data = data;
            applyTheme(data.settings);
            applySeo(data.settings);
            applySections(data.settings);
            const heroSection = document.getElementById("hero");
            const spotSection = document.getElementById("spotRegistration");
            if (heroSection && spotSection && heroSection.parentNode) {
                heroSection.parentNode.insertBefore(spotSection, heroSection.nextSibling);
            }
            renderHero(data.settings);
            renderSpotRegistration(data.settings);
            renderAbout(data);
            renderEvents(data.events || []);
            const scheduleDate = document.getElementById("scheduleDate");
            if (scheduleDate) scheduleDate.textContent = formatDate(data.settings.event_date) || "";
            renderSchedule(data.schedule || []);
            renderProgramme(data.programme || []);
            renderDepartments(data.departments || []);
            renderGallery(data.gallery || []);
            renderSponsors(data.sponsors || []);
            renderCoordinators(data.coordinators || []);
            renderInvitation(data);
            renderContact(data);
            renderFooter(data);
            hideEmptyOptional(data);
            reveal();
            if (window.YugaRegister && typeof window.YugaRegister.refreshButtons === "function") {
                window.YugaRegister.refreshButtons();
            }
            if (location.hash) {
                const target = document.querySelector(location.hash);
                if (target) target.scrollIntoView();
            }
        } catch (err) {
            status.hidden = false;
            status.textContent = "YUGA'27 content could not be loaded. Please try again later.";
        }
    }

    boot();
})();
