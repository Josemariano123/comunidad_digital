/* ==========================================================
   COMUNIDAD DIGITAL
   ARCHIVO: app/static/js/upload.js
   Zona de arrastre y validacion previa del archivo.
   (El servidor vuelve a validar todo: esto solo mejora la experiencia.)
   ========================================================== */

(() => {
    "use strict";

    const form = document.getElementById("upload-form");
    const zone = document.getElementById("dropzone");
    const input = document.getElementById("file");
    const label = document.getElementById("dropzone-file");
    const error = document.getElementById("file-error");
    const submit = document.getElementById("upload-submit");

    if (!form || !zone || !input) {
        return;
    }

    // En la pantalla de edicion el archivo es opcional (si no se elige, se conserva el actual).
    const fileIsOptional = form.dataset.optionalFile === "true";

    const maxBytes = Number(form.dataset.maxMb || 16) * 1024 * 1024;
    const allowed = (form.dataset.allowed || "").split(",").filter(Boolean);

    function formatSize(bytes) {

        if (bytes < 1024) {
            return bytes + " B";
        }

        if (bytes < 1024 * 1024) {
            return (bytes / 1024).toFixed(1) + " KB";
        }

        return (bytes / (1024 * 1024)).toFixed(1) + " MB";
    }

    function showError(message) {
        error.textContent = message;
        error.hidden = !message;
    }

    function validate(file) {

        const ext = file.name.includes(".") ? file.name.split(".").pop().toLowerCase() : "";

        if (!allowed.includes(ext)) {
            return "Tipo de archivo no permitido (." + (ext || "sin extensión") + ").";
        }

        if (file.size > maxBytes) {
            return "El archivo pesa " + formatSize(file.size) + " y el límite es " + form.dataset.maxMb + " MB.";
        }

        if (file.size === 0) {
            return "El archivo está vacío.";
        }

        return "";
    }

    function refresh() {

        const file = input.files && input.files[0];

        if (!file) {
            label.hidden = true;
            showError("");
            return;
        }

        label.textContent = file.name + " · " + formatSize(file.size);
        label.hidden = false;

        showError(validate(file));
    }

    input.addEventListener("change", refresh);

    ["dragenter", "dragover"].forEach(name => {
        zone.addEventListener(name, event => {
            event.preventDefault();
            zone.classList.add("is-over");
        });
    });

    ["dragleave", "drop"].forEach(name => {
        zone.addEventListener(name, () => zone.classList.remove("is-over"));
    });

    zone.addEventListener("drop", event => {

        event.preventDefault();

        if (event.dataTransfer && event.dataTransfer.files.length) {
            input.files = event.dataTransfer.files;
            refresh();
        }
    });

    form.addEventListener("submit", event => {

        const file = input.files && input.files[0];

        if (!file && fileIsOptional) {
            submit.disabled = true;
            submit.textContent = "Guardando…";
            return;
        }

        const problem = file ? validate(file) : "Selecciona un archivo para subir.";

        if (problem) {
            event.preventDefault();
            showError(problem);
            return;
        }

        // Evita enviar dos veces el mismo formulario.
        submit.disabled = true;
        submit.textContent = fileIsOptional ? "Guardando…" : "Subiendo…";
    });

})();