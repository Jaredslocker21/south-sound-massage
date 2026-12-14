SOUTH SOUND — Study 06 / Independent ribbons

Full replacement package based on the previous Luxury Edition. Back up or commit your working tree first. Extract the shop/ directory into the repository root and review git diff before starting Django.

New: shop/static/css/shop-ribbons.css, shop/static/js/shop-ribbons.js and three SVG ribbon assets. The template loads these only on the homepage. The JavaScript only supplies a pause/resume control; CSS handles animation. With JS disabled or reduced motion enabled, artwork stays static. Existing photographs, layout, routes and offer conditions are preserved. No backend changes, migrations or checkout changes. The concept photography is not actual inventory.

Local preview: open the usual Django homepage, e.g. http://localhost:8001/ in your existing environment. Django integration needs local verification. Do not deploy until tested. To remove the motion layer, remove the two additional includes, the ssm-ribbon-field markup and the ssm-motion-toggle button from shop_index.html.
