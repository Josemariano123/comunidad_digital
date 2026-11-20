
/* =====================================================
   COMUNIDAD DIGITAL
   ARCHIVO: app/static/js/main.js
   FUNCIONES GENERALES DE LA INTERFAZ
   ===================================================== */

(() => {
    "use strict";

    // Elementos del menú
    const menuToggle = document.getElementById("menu-toggle");
    const navLinks = document.getElementById("nav-links");

    // Comprobar que existen
    if (!menuToggle || !navLinks) {
        return;
    }

    // Abrir y cerrar menú móvil
    menuToggle.addEventListener("click", () => {

        const isOpen = navLinks.classList.toggle("show");

        menuToggle.setAttribute(
            "aria-expanded",
            String(isOpen)
        );

        menuToggle.setAttribute(
            "aria-label",
            isOpen ? "Cerrar menú" : "Abrir menú"
        );

        menuToggle.textContent = isOpen ? "×" : "☰";

    });

    // Cerrar menú al seleccionar una opción
    navLinks.querySelectorAll("a").forEach(link => {

        link.addEventListener("click", () => {

            navLinks.classList.remove("show");

            menuToggle.setAttribute("aria-expanded", "false");

            menuToggle.setAttribute("aria-label", "Abrir menú");

            menuToggle.textContent = "☰";

        });

    });

    // Cerrar menú si se cambia a pantalla de escritorio
    window.addEventListener("resize", () => {

        if (window.innerWidth > 768) {

            navLinks.classList.remove("show");

            menuToggle.setAttribute("aria-expanded", "false");

            menuToggle.textContent = "☰";

        }

    });

    console.log("Comunidad Digital: interfaz iniciada.");

})();