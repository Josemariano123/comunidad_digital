/* ==========================================================
   COMUNIDAD DIGITAL
   ARCHIVO: app/static/js/app.js
   Comportamientos comunes: avisos (toasts) y confirmaciones.
   ========================================================== */

(() => {
    "use strict";

    // ---- Avisos: se cierran solos o al hacer clic ----

    document.querySelectorAll(".toast").forEach((toast, index) => {

        const close = () => {
            toast.classList.add("is-leaving");
            setTimeout(() => toast.remove(), 320);
        };

        toast.addEventListener("click", close);
        setTimeout(close, 6000 + index * 600);
    });

    // ---- Confirmar acciones destructivas: <form data-confirm="..."> ----

    document.addEventListener("submit", event => {

        const form = event.target;

        if (!(form instanceof HTMLFormElement)) {
            return;
        }

        const message = form.dataset.confirm;

        if (message && !window.confirm(message)) {
            event.preventDefault();
        }
    });

})();