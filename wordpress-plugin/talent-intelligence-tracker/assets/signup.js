/* One independent controller per S1 placement. */
(() => {
    // Search and flags follow the picker in dk-forge/ai-layoff-tracker PR 780.
    function signupFlag(country) {
        const marker = document.createElement('span');
        marker.className = 'tit-signup-flag';
        marker.setAttribute('aria-hidden', 'true');
        marker.hidden = !/^[A-Z]{2}$/.test(country || '');
        if (!marker.hidden) {
            const [column, row] = [...country].map(letter => (letter.charCodeAt(0) - 65) * 4);
            marker.style.backgroundPosition = `${column}% ${row}%`;
        }
        return marker;
    }

    // One shared place hierarchy (city, metro, state, country, world region): assets/locations.v1.json.
    const fold = text => text.normalize('NFD').replace(/\p{M}/gu, '').toLowerCase().replace(/[^a-z0-9]+/g, ' ').trim();
    const places = { promise: null, data: null, index: null };

    function loadPlaces(url) {
        if (!places.promise) {
            places.promise = fetch(url, { credentials: 'same-origin' })
                .then(response => {
                    if (!response.ok) throw new Error('Places unavailable');
                    return response.json();
                })
                .then(data => {
                    const cities = new Map(data.cities.map(row => [row[0], row]));
                    const name = id => (cities.get(id)?.[1] || data.metros[id]?.n || data.admin[id]?.n
                        || data.countries[id]?.n || data.regions[id]);
                    const index = [...Object.keys(data.metros), ...Object.keys(data.admin),
                        ...Object.keys(data.countries), ...cities.keys()].map(id => ({
                        id, key: fold(name(id)), pop: cities.has(id) ? cities.get(id)[4] : 5e6,
                    }));
                    Object.assign(places, { data, cities, name, index });
                    return data;
                })
                .catch(error => { places.promise = null; throw error; });
        }
        return places.promise;
    }

    function placeParts(id) {
        const { data, cities } = places;
        id = data.legacy[id] || id;
        const city = cities.get(id);
        if (city) return { city: id, metro: city[5], state: city[3], country: city[2] };
        if (data.metros[id]) return { city: '', metro: id, state: data.metros[id].a, country: data.metros[id].c };
        if (data.admin[id]) return { city: '', metro: '', state: id, country: data.admin[id].c };
        return { city: '', metro: '', state: '', country: id };
    }

    // "City, State, Country" in the US, Canada and the UK; "City, Country" elsewhere.
    function placeLabel(id) {
        const part = placeParts(id);
        const label = [];
        const first = part.city || part.metro;
        if (first) label.push(places.name(first));
        if (part.state && (['US', 'CA', 'GB'].includes(part.country) || !first)) label.push(places.name(part.state));
        label.push(places.name(part.country));
        return label.join(', ');
    }

    function placeMatches(query, limit = 5, broadOnly = false) {
        const key = fold(query);
        if (!key || !places.data) return [];
        const found = [];
        for (const entry of places.index) {
            if (broadOnly && (entry.id.startsWith('gn:') || entry.id.startsWith('metro:'))) continue;
            let rank;
            if (entry.key === key) rank = 0;
            else if (entry.key.startsWith(key)) rank = 1;
            else if (entry.key.split(' ').some(word => word.startsWith(key))) rank = 2;
            else continue;
            found.push([rank, -entry.pop, entry.id]);
        }
        found.sort((a, b) => a[0] - b[0] || a[1] - b[1] || (a[2] < b[2] ? -1 : 1));
        let ids = found.slice(0, limit).map(item => item[2]);
        const alias = places.data.aliases[key];
        if (alias && !broadOnly) ids = [alias, ...ids.filter(id => id !== alias)].slice(0, limit);
        return ids.map(id => ({ value: id, label: placeLabel(id), country: placeParts(id).country }));
    }

    function enhancePicker(picker) {
        const select = picker.querySelector('select');
        const label = picker.querySelector('label');
        const tellLabel = picker.querySelector('.tit-signup-tell');
        const tell = tellLabel.querySelector('input');
        let required = select.required;
        const choices = [...select.options];
        const isPlaces = picker.dataset.picker === 'places';
        const placesUrl = picker.closest('form')?.dataset.locations;
        const search = document.createElement('input');
        const list = document.createElement('ul');
        const status = document.createElement('span');
        search.type = 'text';
        search.id = `${select.id}-search`;
        search.placeholder = 'Type to search';
        search.autocomplete = 'off';
        search.required = required;
        search.setAttribute('role', 'combobox');
        search.setAttribute('aria-autocomplete', 'list');
        search.setAttribute('aria-expanded', 'false');
        list.id = `${select.id}-results`;
        list.className = 'tit-signup-results';
        list.setAttribute('role', 'listbox');
        list.setAttribute('aria-label', label.textContent);
        list.hidden = true;
        search.setAttribute('aria-controls', list.id);
        status.className = 'tit-signup-search-status';
        status.setAttribute('role', 'status');
        select.after(search);
        select.parentElement.after(list, status);
        select.hidden = true;
        select.required = false;
        label.htmlFor = search.id;
        let active = -1;
        let editing = false;
        const matchKey = text => text.normalize('NFD').replace(/\p{M}/gu, '').toLowerCase();

        function sync() {
            const option = select.selectedOptions[0];
            search.value = option.value ? option.textContent.trim() : '';
            search.setCustomValidity('');
            const custom = option.value === 'other';
            tellLabel.hidden = !custom;
            tell.disabled = !custom;
            tell.required = custom && required;
            if (!custom) tell.value = '';
            const flag = picker.querySelector('.tit-signup-select .tit-signup-flag');
            if (flag) flag.replaceWith(signupFlag(option.dataset.country));
        }

        function close() {
            list.hidden = true;
            search.setAttribute('aria-expanded', 'false');
            search.removeAttribute('aria-activedescendant');
            status.textContent = '';
            active = -1;
            editing = false;
        }

        function selectOption(option) {
            if (isPlaces && option.value && option.value !== 'other' && !option.tagName) {
                select.querySelectorAll('option[data-dynamic]').forEach(node => node.remove());
                const dynamic = new Option(option.label, option.value);
                dynamic.dataset.dynamic = '';
                dynamic.dataset.country = option.country || '';
                select.add(dynamic);
                option = dynamic;
            }
            select.value = option.value;
            select.dispatchEvent(new Event('change', { bubbles: true }));
            (option.value === 'other' ? tell : search).focus();
        }

        function candidates(query) {
            if (isPlaces) {
                const found = placeMatches(query);
                if (found.length || !query.includes(',')) return found;
                // Typed an unlisted town: offer its state or country so nothing is lost.
                const broad = placeMatches(query.split(',').pop(), 2, true);
                return broad.map(place => ({ ...place, label: `Not listed? Use ${place.label}` }));
            }
            const key = matchKey(query.trim());
            const prefix = option => matchKey(option.textContent.trim()).startsWith(key)
                || matchKey(option.value) === key;
            return choices.filter(option => option.value && option.value !== 'other'
                && (prefix(option) || matchKey(option.textContent).includes(key)))
                .sort((a, b) => Number(prefix(b)) - Number(prefix(a)))
                .map(option => ({ option, value: option.value, label: option.textContent.trim(), country: option.dataset.country }));
        }

        function open(query = '') {
            if (isPlaces && !places.data) {
                status.textContent = 'Loading places…';
                list.hidden = true;
                loadPlaces(placesUrl).then(() => { if (editing || document.activeElement === search) open(search.value); })
                    .catch(() => { status.textContent = 'Places could not load. Choose Not listed and tell us.'; list.replaceChildren(otherItem()); list.hidden = false; });
                return;
            }
            const key = matchKey(query.trim());
            if (isPlaces && !key) {
                list.hidden = true;
                status.textContent = 'Type a city, state or country';
                search.setAttribute('aria-expanded', 'false');
                return;
            }
            const matched = candidates(query);
            const shown = matched.map(match => makeItem(match, match.value === select.value));
            shown.push(otherItem());
            if (!required && !key && select.value) shown.unshift(makeItem({ value: '', label: 'Clear selection', option: choices[0] }, false));
            list.replaceChildren(...shown);
            active = -1;
            search.removeAttribute('aria-activedescendant');
            search.setAttribute('aria-expanded', 'true');
            status.textContent = matched.length
                ? `${matched.length} ${matched.length === 1 ? 'result' : 'results'}`
                : ('No matches. Choose Not listed to tell us.');
            list.hidden = false;
            list.scrollTop = 0;
        }

        function makeItem(match, selected) {
            const item = document.createElement('li');
            item.id = `${list.id}-${list.children.length + Math.random().toString(36).slice(2, 7)}`;
            item.setAttribute('role', 'option');
            item.setAttribute('aria-selected', String(selected));
            if (match.country) item.append(signupFlag(match.country));
            const text = document.createElement('span');
            text.textContent = match.label;
            item.append(text);
            item.addEventListener('mousedown', event => event.preventDefault());
            item.addEventListener('click', () => selectOption(match.option || match));
            return item;
        }

        function otherItem() {
            const other = choices.find(option => option.value === 'other');
            return makeItem({ option: other, value: 'other', label: other.textContent.trim() }, other.value === select.value);
        }

        select.addEventListener('change', () => { close(); sync(); });
        search.addEventListener('focus', () => search.select());
        search.addEventListener('click', () => {
            if (list.hidden) {
                search.select();
                open();
            }
        });
        search.addEventListener('input', () => {
            editing = true;
            search.setCustomValidity('Choose a result or select Not listed.');
            open(search.value);
        });
        search.addEventListener('keydown', event => {
            if (event.isComposing) return;
            if (event.key === 'Escape' && !list.hidden) {
                event.preventDefault();
                event.stopPropagation();
                close();
                sync();
            } else if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
                event.preventDefault();
                if (list.hidden) open();
                const items = [...list.children];
                if (!items.length) return;
                const change = event.key === 'ArrowDown' ? 1 : -1;
                active = (active === -1 && change === -1 ? items.length - 1
                    : (active + change + items.length) % items.length);
                items.forEach((item, index) => {
                    item.setAttribute('aria-selected', String(index === active));
                });
                const item = items[active];
                search.setAttribute('aria-activedescendant', item.id);
                item.scrollIntoView({ block: 'nearest' });
            } else if (event.key === 'Enter' && !list.hidden) {
                event.preventDefault();
                if (active >= 0) list.children[active].click();
            }
        });
        search.addEventListener('blur', () => {
            if (editing && !search.value && !required) select.value = '';
            close();
            sync();
        });
        sync();
        return {
            search, sync,
            setRequired(value) {
                required = value;
                search.required = value;
                if (!value) search.setCustomValidity('');
            },
        };
    }

    function initForm(form) {
        const main = [...form.querySelectorAll('[data-picker]')];
        const otherPicker = main.pop();
        const other = form.querySelector('[data-other]');
        const add = form.querySelector('[data-add-place]');
        const chips = form.querySelector('.tit-signup-chips');
        const consentError = form.querySelector('.tit-signup-error');
        const result = form.querySelector('.tit-signup-result');
        const submit = form.querySelector('[type=submit]');
        const selected = new Map();
        let pending;

        function read(picker) {
            const select = picker.querySelector('select');
            const option = select.selectedOptions[0];
            const input = picker.querySelector('.tit-signup-tell input');
            const suggestion = option.value === 'other' ? input.value.trim() : '';
            return { value: option.value, suggestion, label: suggestion || option.textContent.trim(), country: option.dataset.country };
        }

        const mainControls = main.map(enhancePicker);
        // Place, industry and role are required only for the hiring and layoff emails.
        const profileBoxes = [...form.querySelectorAll('[name=consent][value=talent], [name=consent][value=layoff]')];
        const syncRequired = () => {
            const needed = profileBoxes.some(box => box.checked);
            for (const control of mainControls) control.setRequired(needed);
        };
        syncRequired();
        const otherControl = enhancePicker(otherPicker);

        function showOther(show) {
            add.setAttribute('aria-expanded', String(show));
            other.hidden = !show;
            if (show) otherControl.search.focus();
            else {
                otherPicker.querySelector('select').value = '';
                otherControl.sync();
            }
        }

        function savePlace() {
            const choice = read(otherPicker);
            if (!choice.value || (choice.value === 'other' && !choice.suggestion)) {
                result.textContent = 'Choose a place or tell us which place to add.';
                (choice.value === 'other' ? otherPicker.querySelector('.tit-signup-tell input') : otherControl.search).focus();
                return false;
            }
            const key = choice.suggestion ? `other:${choice.suggestion.toLowerCase()}` : choice.value;
            if (!selected.has(key)) {
                if (selected.size >= 100) {
                    result.textContent = 'Remove a place before adding another.';
                    return false;
                }
                const item = document.createElement('li');
                if (choice.country) item.append(signupFlag(choice.country));
                const label = document.createElement('span');
                label.textContent = choice.label;
                const remove = document.createElement('button');
                remove.type = 'button';
                remove.textContent = '×';
                remove.setAttribute('aria-label', `Remove ${choice.label}`);
                remove.addEventListener('click', () => {
                    selected.delete(key);
                    item.remove();
                    add.focus();
                });
                item.append(label, remove);
                chips.append(item);
                selected.set(key, choice);
            }
            result.textContent = '';
            showOther(false);
            add.focus();
            return true;
        }
        add.addEventListener('click', () => showOther(other.hidden));
        form.querySelector('[data-save-place]').addEventListener('click', savePlace);
        form.addEventListener('change', event => {
            if (event.target.name === 'consent') {
                consentError.hidden = true;
                syncRequired();
            }
        });
        form.addEventListener('submit', async event => {
            event.preventDefault();
            if (submit.disabled) return;
            const consent = [...form.querySelectorAll('[name=consent]:checked')].map(input => input.value);
            if (!consent.length) {
                consentError.hidden = false;
                form.querySelector('[name=consent]').focus();
                return;
            }
            if (!other.hidden && read(otherPicker).value && !savePlace()) return;
            const valuesOnly = ({ value, suggestion }) => ({ value, suggestion });
            const [place, industry, role] = main.map(picker => valuesOnly(read(picker)));
            const payload = {
                version: form.dataset.version,
                placement: form.closest('.tit-signup').dataset.placement,
                email: form.elements.email.value.trim(), website: form.elements.website.value,
                place, industry, role, other: [...selected.values()].map(valuesOnly), consent,
            };
            const signature = JSON.stringify(payload);
            if (signature !== pending?.signature) pending = { signature, id: crypto.randomUUID() };
            submit.disabled = true;
            result.textContent = 'Sending…';
            try {
                const response = await fetch(form.dataset.endpoint, {
                    method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ ...payload, id: pending.id }),
                });
                if (!response.ok) throw new Error('Signup request failed');
                const { code } = await response.json();
                if (code !== 'pending' && code !== 'requested') throw new Error('Unexpected signup response');
                result.textContent = code === 'pending'
                    ? 'Your request was saved. Confirmation email is temporarily unavailable.'
                    : 'Check your inbox for a confirmation link if these subscriptions need confirmation.';
                form.reset();
                for (const control of mainControls) control.sync();
                syncRequired();
                showOther(false);
                chips.replaceChildren();
                selected.clear();
                pending = undefined;
            } catch {
                result.textContent = 'We could not submit your request. Please try again in a minute.';
            } finally {
                submit.disabled = false;
            }
        });
        form.hidden = false;
    }

    document.querySelectorAll('.tit-signup form[data-endpoint]').forEach(initForm);
    for (const launcher of document.querySelectorAll('[data-signup-view]')) {
        const button = launcher.querySelector('button');
        const status = launcher.querySelector('[role=status]');
        const dialog = document.createElement('dialog');
        if (typeof dialog.showModal !== 'function') return;
        dialog.className = 'tit-signup-dialog';
        dialog.id = launcher.id + '-dialog';
        button.setAttribute('aria-haspopup', 'dialog');
        button.setAttribute('aria-controls', dialog.id);

        const toolbar = document.createElement('div');
        toolbar.className = 'tit-signup-dialog-toolbar';
        const close = document.createElement('button');
        close.type = 'button';
        close.autofocus = true;
        close.setAttribute('aria-label', 'Close');
        close.textContent = '×';
        toolbar.append(close);
        const content = document.createElement('div');
        content.className = 'tit-signup-dialog-content';
        dialog.append(toolbar, content);
        launcher.append(dialog);

        let trigger = button;
        let startedOutside = false;
        const viewport = window.visualViewport;
        function fitViewport() {
            if (!viewport) return;
            dialog.style.setProperty('--signup-viewport-height', viewport.height + 'px');
            dialog.style.setProperty('--signup-viewport-top', viewport.offsetTop + 'px');
        }
        close.addEventListener('click', () => dialog.close());
        dialog.addEventListener('pointerdown', event => { startedOutside = event.target === dialog; });
        dialog.addEventListener('click', event => {
            if (startedOutside && event.target === dialog) dialog.close();
            startedOutside = false;
        });
        dialog.addEventListener('close', () => {
            if (dialog.open) return;
            viewport?.removeEventListener('resize', fitViewport);
            viewport?.removeEventListener('scroll', fitViewport);
            trigger.focus({ preventScroll: true });
        });
        dialog.addEventListener('keydown', event => {
            if (event.key !== 'Tab' || event.defaultPrevented) return;
            const stops = [...dialog.querySelectorAll('button, input, select, textarea, a[href], summary, [tabindex]')]
                .filter(node => node.tabIndex >= 0 && !node.matches(':disabled')
                    && node.getClientRects().length && getComputedStyle(node).visibility === 'visible'
                    && (!node.closest('details:not([open])') || node.closest('summary')));
            const first = stops[0];
            const last = stops.at(-1);
            if (document.activeElement !== (event.shiftKey ? first : last)) return;
            event.preventDefault();
            (event.shiftKey ? last : first).focus();
        });
        function show(opener) {
            if (document.querySelector('.tit-signup-dialog[open]')) return;
            trigger = opener;
            fitViewport();
            dialog.showModal();
            viewport?.addEventListener('resize', fitViewport);
            viewport?.addEventListener('scroll', fitViewport);
        }
        async function open(event) {
            event?.preventDefault();
            const opener = event?.currentTarget || button;
            if (content.firstElementChild) {
                show(opener);
                return;
            }
            if (button.disabled) return;
            button.disabled = true;
            status.textContent = 'Loading…';
            try {
                const response = await fetch(launcher.dataset.signupView, { credentials: 'same-origin' });
                if (!response.ok) throw new Error('Signup form unavailable');
                const { html } = await response.json();
                const template = document.createElement('template');
                template.innerHTML = html;
                const form = template.content.querySelector('.tit-signup form[data-endpoint]');
                const heading = template.content.querySelector('.tit-signup-heading h2[id]');
                if (!form || !heading) throw new Error('Signup form unavailable');
                // The REST response has its own PHP counter. Namespace its IDs
                // before mounting beside the footer or another shortcode.
                for (const node of template.content.querySelectorAll('[id], [for], [aria-labelledby], [aria-describedby], [aria-controls]')) {
                    for (const attr of ['id', 'for', 'aria-labelledby', 'aria-describedby', 'aria-controls']) {
                        if (node.hasAttribute(attr)) node.setAttribute(attr, launcher.id + '-' + node.getAttribute(attr));
                    }
                }
                content.append(template.content);
                initForm(form);
                dialog.setAttribute('aria-labelledby', heading.id);
                button.disabled = false;
                status.textContent = '';
                show(opener);
            } catch {
                content.replaceChildren();
                status.textContent = 'The signup form could not load. Please try again.';
                button.disabled = false;
            }
        }
        button.addEventListener('click', open);
        if (launcher.id === 'alt-digest') {
            document.querySelector('#tit-cta-digest')?.addEventListener('click', open);
            if (location.hash === '#alt-digest') open();
        }
    }
})();
