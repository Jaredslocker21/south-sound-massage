/* Keep the top navigation predictable for mouse, touch and keyboard. */
document.addEventListener('DOMContentLoaded', () => {
    const nav = document.querySelector('.ssm-admin-nav');
    if (!nav) return;
    const menus = Array.from(nav.querySelectorAll('.ssm-admin-menu'));
    const closeOthers = (except) => {
        menus.forEach(menu => {
            if (menu !== except) menu.open = false;
        });
    };
    menus.forEach(menu => {
        menu.addEventListener('pointerleave', event => {
            if (event.pointerType === 'mouse') menu.open = false;
        });
        menu.addEventListener('toggle', () => {
            if (menu.open) closeOthers(menu);
        });
    });
    document.addEventListener('click', event => {
        if (!nav.contains(event.target) || event.target.closest('a')) closeOthers();
    });
    document.addEventListener('focusin', event => {
        if (!nav.contains(event.target)) closeOthers();
    });
    document.addEventListener('keydown', event => {
        if (event.key !== 'Escape') return;
        const open = menus.find(menu => menu.open);
        if (!open) return;
        closeOthers();
        open.querySelector('summary').focus();
    });
});
