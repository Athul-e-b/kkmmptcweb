/* Public settings menu: staff sign-in, appearance, accessibility, downloads. */
(function () {
    if (window.__kkmSettings) return;
    window.__kkmSettings = true;

    var KEY = 'kkm-settings';
    var root = document.documentElement;

    function readStore() {
        try {
            var raw = localStorage.getItem(KEY);
            var data = raw ? JSON.parse(raw) : {};
            return data && typeof data === 'object' ? data : {};
        } catch (err) {
            return {};
        }
    }

    function writeStore(data) {
        try {
            localStorage.setItem(KEY, JSON.stringify(data));
        } catch (err) { /* storage can be blocked; the page still works */ }
    }

    function systemDark() {
        return window.matchMedia('(prefers-color-scheme: dark)').matches;
    }

    function systemReduce() {
        return window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    }

    function apply(data) {
        var theme = data.theme === 'light' || data.theme === 'dark' ? data.theme : 'system';
        var dark = theme === 'dark' || (theme === 'system' && systemDark());
        root.setAttribute('data-theme', dark ? 'dark' : 'light');
        root.setAttribute('data-theme-choice', theme);
        var color = document.querySelector('meta[name="theme-color"]');
        if (color) color.setAttribute('content', dark ? '#171624' : '#0066FF');

        if (data.font === 'large' || data.font === 'xlarge') root.setAttribute('data-font', data.font);
        else root.removeAttribute('data-font');

        if (data.contrast === 'high') root.setAttribute('data-contrast', 'high');
        else root.removeAttribute('data-contrast');

        var motion = data.motion === 'reduce' || data.motion === 'full' ? data.motion : 'system';
        if (motion === 'reduce' || (motion === 'system' && systemReduce())) root.setAttribute('data-motion', 'reduce');
        else root.removeAttribute('data-motion');
    }

    var state = readStore();
    apply(state);

    function save(next) {
        state = next;
        writeStore(state);
        apply(state);
        paint();
    }

    var host = document.querySelector('[data-kkm-settings]');
    if (!host) return;

    var button = host.querySelector('.kkm-settings-btn');
    var menu = document.createElement('div');
    menu.id = 'kkmSettingsMenu';
    menu.className = 'kkm-settings-menu';
    menu.setAttribute('role', 'menu');
    menu.hidden = true;
    host.appendChild(menu);

    function page(href) {
        var path = location.pathname || '';
        if (href.charAt(0) === '#' && (path === '/' || /\/index\.html$/.test(path))) return href;
        return href;
    }

    function item(html, attrs) {
        var el = document.createElement(attrs.href ? 'a' : 'button');
        el.className = 'kkm-set-item';
        el.innerHTML = html;
        if (attrs.href) {
            el.href = attrs.href;
        } else {
            el.type = 'button';
            el.addEventListener('click', attrs.onClick);
        }
        if (attrs.expanded != null) {
            el.setAttribute('aria-expanded', 'false');
            el.setAttribute('aria-controls', attrs.controls);
        }
        return el;
    }

    var login = item(
        '<i class="fa-solid fa-user-lock" aria-hidden="true"></i><span><strong>Staff Login</strong><small>College staff sign-in</small></span>',
        { href: '/staff-portal/' }
    );

    var appearanceBtn = item(
        '<i class="fa-solid fa-circle-half-stroke" aria-hidden="true"></i><span><strong>Appearance</strong><small>Light, dark, or system</small></span><i class="fa-solid fa-chevron-down kkm-set-chevron" aria-hidden="true"></i>',
        { controls: 'kkmAppearance', expanded: false, onClick: function () { togglePanel('appearance'); } }
    );
    var appearance = document.createElement('div');
    appearance.id = 'kkmAppearance';
    appearance.className = 'kkm-set-panel';
    appearance.hidden = true;
    appearance.innerHTML =
        '<div class="kkm-choice" role="radiogroup" aria-label="Appearance">' +
        '<button type="button" data-theme-choice="light">Light Mode</button>' +
        '<button type="button" data-theme-choice="dark">Dark Mode</button>' +
        '<button type="button" data-theme-choice="system">System Default</button>' +
        '</div>';

    var accessBtn = item(
        '<i class="fa-solid fa-universal-access" aria-hidden="true"></i><span><strong>Accessibility</strong><small>Text, contrast, motion</small></span><i class="fa-solid fa-chevron-down kkm-set-chevron" aria-hidden="true"></i>',
        { controls: 'kkmAccess', expanded: false, onClick: function () { togglePanel('access'); } }
    );
    var access = document.createElement('div');
    access.id = 'kkmAccess';
    access.className = 'kkm-set-panel';
    access.hidden = true;
    access.innerHTML =
        '<p class="kkm-set-label" id="kkmFontLabel">Font size</p>' +
        '<div class="kkm-choice" role="radiogroup" aria-labelledby="kkmFontLabel">' +
        '<button type="button" data-font-choice="normal">Normal</button>' +
        '<button type="button" data-font-choice="large">Large</button>' +
        '<button type="button" data-font-choice="xlarge">Extra Large</button>' +
        '</div>' +
        '<label class="kkm-switch"><input type="checkbox" data-contrast-toggle><span>High contrast</span></label>' +
        '<label class="kkm-switch"><input type="checkbox" data-motion-toggle><span>Reduced motion</span></label>' +
        '<button type="button" class="kkm-reset" data-reset>Reset to default</button>';

    var downloadsBtn = item(
        '<i class="fa-solid fa-download" aria-hidden="true"></i><span><strong>Downloads &amp; Resources</strong><small>Published college documents</small></span><i class="fa-solid fa-chevron-down kkm-set-chevron" aria-hidden="true"></i>',
        { controls: 'kkmDownloads', expanded: false, onClick: function () { togglePanel('downloads'); } }
    );
    var downloads = document.createElement('div');
    downloads.id = 'kkmDownloads';
    downloads.className = 'kkm-set-panel';
    downloads.hidden = true;

    menu.appendChild(login);
    menu.appendChild(appearanceBtn);
    menu.appendChild(appearance);
    menu.appendChild(accessBtn);
    menu.appendChild(access);
    menu.appendChild(downloadsBtn);
    menu.appendChild(downloads);

    function safeUrl(value) {
        if (!value) return '';
        try {
            var parsed = new URL(String(value), location.origin);
            if (parsed.protocol !== 'http:' && parsed.protocol !== 'https:') return '';
            return parsed.href;
        } catch (err) {
            return '';
        }
    }

    function linkRow(href, title) {
        var a = document.createElement('a');
        a.className = 'kkm-set-link';
        a.href = href;
        a.textContent = title;
        return a;
    }

    function loadDownloads() {
        downloads.innerHTML = '';
        downloads.appendChild(linkRow(page('index.html#downloads'), 'View all downloads'));
        downloads.appendChild(linkRow('admissions.html', 'Admissions'));
        downloads.appendChild(linkRow('departments.html', 'Syllabus and departments'));
        downloads.appendChild(linkRow('first-year.html', 'First-year curriculum'));
        var seen = {};
        function addFile(title, url) {
            var href = safeUrl(url);
            if (!href || seen[href]) return;
            seen[href] = true;
            downloads.appendChild(linkRow(href, title || 'College document'));
        }
        fetch('/api/notices').then(function (res) { return res.ok ? res.json() : []; }).then(function (rows) {
            (Array.isArray(rows) ? rows : []).forEach(function (row) {
                addFile(row.title, row.document_url || row.link_url);
            });
        }).catch(function () {});
        fetch('/api/first-year/resources').then(function (res) { return res.ok ? res.json() : {}; }).then(function (body) {
            var rows = body && Array.isArray(body.resources) ? body.resources : [];
            rows.forEach(function (row) { addFile(row.title, row.file_url); });
        }).catch(function () {});
    }

    function paint() {
        var theme = root.getAttribute('data-theme-choice') || 'system';
        appearance.querySelectorAll('[data-theme-choice]').forEach(function (el) {
            var on = el.getAttribute('data-theme-choice') === theme;
            el.setAttribute('aria-checked', on ? 'true' : 'false');
            el.classList.toggle('is-active', on);
        });
        var font = root.getAttribute('data-font') || 'normal';
        access.querySelectorAll('[data-font-choice]').forEach(function (el) {
            var on = el.getAttribute('data-font-choice') === font;
            el.setAttribute('aria-checked', on ? 'true' : 'false');
            el.classList.toggle('is-active', on);
        });
        var contrast = access.querySelector('[data-contrast-toggle]');
        var motion = access.querySelector('[data-motion-toggle]');
        if (contrast) contrast.checked = root.getAttribute('data-contrast') === 'high';
        if (motion) {
            if (state.motion === 'reduce') motion.checked = true;
            else if (state.motion === 'full') motion.checked = false;
            else motion.checked = systemReduce();
        }
    }

    function togglePanel(name) {
        var map = { appearance: [appearanceBtn, appearance], access: [accessBtn, access], downloads: [downloadsBtn, downloads] };
        Object.keys(map).forEach(function (key) {
            var open = key === name && map[key][1].hidden;
            map[key][1].hidden = !open;
            map[key][0].setAttribute('aria-expanded', open ? 'true' : 'false');
        });
        if (name === 'downloads' && !downloads.hidden && !downloads.dataset.loaded) {
            downloads.dataset.loaded = '1';
            loadDownloads();
        }
    }

    function focusables() {
        return Array.prototype.slice.call(menu.querySelectorAll('a, button, input')).filter(function (el) {
            return !el.closest('[hidden]');
        });
    }

    function placeMenu() {
        var bounds = button.getBoundingClientRect();
        var edge = Math.min(window.innerWidth - 8, bounds.right);
        var width = Math.min(304, Math.max(180, edge - 8));
        menu.style.position = 'fixed';
        menu.style.top = Math.round(bounds.bottom + 6) + 'px';
        menu.style.right = Math.round(window.innerWidth - edge) + 'px';
        menu.style.left = 'auto';
        menu.style.width = width + 'px';
    }

    function openMenu() {
        menu.hidden = false;
        button.setAttribute('aria-expanded', 'true');
        placeMenu();
        paint();
        var first = focusables()[0];
        if (first) first.focus();
    }

    function closeMenu() {
        if (menu.hidden) return;
        menu.hidden = true;
        button.setAttribute('aria-expanded', 'false');
        appearance.hidden = true;
        access.hidden = true;
        downloads.hidden = true;
        appearanceBtn.setAttribute('aria-expanded', 'false');
        accessBtn.setAttribute('aria-expanded', 'false');
        downloadsBtn.setAttribute('aria-expanded', 'false');
    }

    button.addEventListener('click', function (event) {
        event.stopPropagation();
        if (menu.hidden) openMenu();
        else closeMenu();
    });

    appearance.addEventListener('click', function (event) {
        var choice = event.target.closest('[data-theme-choice]');
        if (!choice) return;
        save(Object.assign({}, state, { theme: choice.getAttribute('data-theme-choice') }));
    });
    access.addEventListener('click', function (event) {
        var font = event.target.closest('[data-font-choice]');
        if (font) save(Object.assign({}, state, { font: font.getAttribute('data-font-choice') }));
        if (event.target.closest('[data-reset]')) save({});
    });
    access.addEventListener('change', function (event) {
        if (event.target.matches('[data-contrast-toggle]')) {
            save(Object.assign({}, state, { contrast: event.target.checked ? 'high' : 'off' }));
        }
        if (event.target.matches('[data-motion-toggle]')) {
            save(Object.assign({}, state, { motion: event.target.checked ? 'reduce' : 'full' }));
        }
    });

    document.addEventListener('click', function (event) {
        if (!host.contains(event.target)) closeMenu();
    });
    window.addEventListener('resize', function () {
        if (!menu.hidden) placeMenu();
    });
    document.addEventListener('keydown', function (event) {
        if (event.key === 'Escape') {
            if (!menu.hidden) {
                closeMenu();
                button.focus();
            }
            return;
        }
        if (menu.hidden || (event.key !== 'ArrowDown' && event.key !== 'ArrowUp')) return;
        var items = focusables();
        var index = items.indexOf(document.activeElement);
        if (index === -1) return;
        event.preventDefault();
        var next = event.key === 'ArrowDown' ? items[index + 1] || items[0] : items[index - 1] || items[items.length - 1];
        next.focus();
    });

    window.matchMedia('(prefers-color-scheme: dark)').addEventListener('change', function () {
        if ((state.theme || 'system') === 'system') apply(state);
    });
    window.matchMedia('(prefers-reduced-motion: reduce)').addEventListener('change', function () {
        if (state.motion !== 'reduce' && state.motion !== 'full') apply(state);
    });

    paint();
})();
