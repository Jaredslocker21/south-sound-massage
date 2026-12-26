/* Preview a chosen local file before saving. No network request or upload here. */
document.addEventListener('DOMContentLoaded', function () {
    const editor = document.querySelector('.ssm-marketing-editor');
    if (!editor) return;

    for (let slot = 1; slot <= 3; slot++) {
        const input = editor.querySelector('#id_slider_img' + slot);
        const clear = editor.querySelector('#slider_img' + slot + '-clear_id');
        const preview = editor.querySelector('[data-banner-slot="' + slot + '"]');
        if (!input || !preview) continue;
        const image = preview.querySelector('[data-banner-image]');
        const empty = preview.querySelector('[data-banner-empty]');
        const original = image.getAttribute('src');
        let localUrl = null;

        function updatePreview() {
            if (localUrl) URL.revokeObjectURL(localUrl);
            localUrl = null;
            const selected = input.files && input.files[0];
            if (selected) localUrl = URL.createObjectURL(selected);
            const src = localUrl || ((!clear || !clear.checked) && original);
            if (src) {
                image.src = src;
                image.hidden = false;
                empty.hidden = true;
            } else {
                image.removeAttribute('src');
                image.hidden = true;
                empty.hidden = false;
                empty.textContent = clear && clear.checked ? 'Image will be removed on save' : 'No image uploaded';
            }
        }

        input.addEventListener('change', updatePreview);
        if (clear) clear.addEventListener('change', updatePreview);
        window.addEventListener('pagehide', function () {
            if (localUrl) URL.revokeObjectURL(localUrl);
        }, {once: true});
    }
});
