/* =====================================
   MOBILE NAVBAR AUTO-CLOSE
===================================== */

document.addEventListener("click", function (event) {

    // Only apply to mobile navigation
    if (window.innerWidth >= 992) return;

    const menu = document.getElementById("navbarNav");
    const toggle = document.querySelector(".navbar-toggler");

    if (!menu || !toggle) return;

    // Only continue if the menu is open
    if (!menu.classList.contains("show")) return;

    const clickedInsideMenu = menu.contains(event.target);
    const clickedToggle = toggle.contains(event.target);
    const clickedLink = event.target.closest("a");

    // Close when clicking outside or selecting a link
    if (
        (!clickedInsideMenu && !clickedToggle) ||
        (clickedInsideMenu && clickedLink)
    ) {
        $(menu).collapse("hide");
    }

});


/* Close with Escape key */

document.addEventListener("keydown", function (event) {

    if (event.key === "Escape" && window.innerWidth < 992) {

        $("#navbarNav").collapse("hide");

    }

});