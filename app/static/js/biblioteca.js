/* ==========================================================
   COMUNIDAD DIGITAL
   ARCHIVO: app/static/js/biblioteca.js
   Alterna entre vista de cuadricula y de tabla (y la recuerda).
   ========================================================== */

(() => {
    "use strict";

    const catalog = document.getElementById("catalog");
    const buttons = document.querySelectorAll(".view-btn");

    if (!catalog || !buttons.length) {
        return;
    }

    const STORAGE_KEY = "comunidad_vista_catalogo";

    function setView(view) {

        catalog.dataset.view = view;

        buttons.forEach(button => {
            button.setAttribute("aria-pressed", String(button.dataset.view === view));
        });

        try {
            localStorage.setItem(STORAGE_KEY, view);
        } catch (error) {
            /* El navegador puede bloquear el almacenamiento: no es grave. */
        }
    }

    buttons.forEach(button => {
        button.addEventListener("click", () => setView(button.dataset.view));
    });

    let saved = "grid";

    try {
        saved = localStorage.getItem(STORAGE_KEY) || "grid";
    } catch (error) {
        saved = "grid";
    }

    setView(saved === "table" ? "table" : "grid");

})();