/* One independent controller per S1 placement. */
(() => {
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

        function flag(image, url) {
            image.hidden = !url;
            if (url) image.src = url;
            else image.removeAttribute('src');
        }

        function sync(picker) {
            const select = picker.querySelector('select');
            const tell = picker.querySelector('.tit-signup-tell');
            const input = tell.querySelector('input');
            const option = select.selectedOptions[0];
            const image = picker.querySelector('img');
            if (image) flag(image, option.dataset.flag);
            const custom = option.value === 'other';
            tell.hidden = !custom;
            input.disabled = !custom;
            input.required = custom;
            if (!custom) input.value = '';
        }

        function read(picker) {
            const select = picker.querySelector('select');
            const option = select.selectedOptions[0];
            const input = picker.querySelector('.tit-signup-tell input');
            const suggestion = option.value === 'other' ? input.value.trim() : '';
            return { value: option.value, suggestion, label: suggestion || option.textContent.trim(), flag: option.dataset.flag };
        }

        for (const picker of [...main, otherPicker]) {
            picker.querySelector('select').addEventListener('change', () => sync(picker));
            sync(picker);
        }

        function showOther(show) {
            add.setAttribute('aria-expanded', String(show));
            other.hidden = !show;
            if (show) otherPicker.querySelector('select').focus();
            else {
                otherPicker.querySelector('select').value = '';
                sync(otherPicker);
            }
        }

        function savePlace() {
            const choice = read(otherPicker);
            if (!choice.value || (choice.value === 'other' && !choice.suggestion)) {
                result.textContent = 'Choose a place or tell us which place to add.';
                otherPicker.querySelector(choice.value === 'other' ? 'input' : 'select').focus();
                return false;
            }
            const key = choice.suggestion ? `other:${choice.suggestion.toLowerCase()}` : choice.value;
            if (!selected.has(key)) {
                if (selected.size >= 100) {
                    result.textContent = 'Remove a place before adding another.';
                    return false;
                }
                const item = document.createElement('li');
                if (choice.flag) {
                    const image = document.createElement('img');
                    image.alt = '';
                    image.width = 20;
                    image.height = 14;
                    flag(image, choice.flag);
                    item.append(image);
                }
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
            if (event.target.name === 'consent') consentError.hidden = true;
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
            const [place, industry, role] = main.map(read);
            const payload = {
                version: form.dataset.version,
                placement: form.closest('.tit-signup').dataset.placement,
                email: form.elements.email.value.trim(), website: form.elements.website.value,
                place, industry, role, other: [...selected.values()], consent,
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
                for (const picker of main) sync(picker);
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
