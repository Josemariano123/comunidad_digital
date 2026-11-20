/* ==========================================================
   COMUNIDAD DIGITAL
   ARCHIVO: app/static/js/three_scene.js

   ESCENA 3D DE INICIO
   - Biblioteca curva que envuelve al espectador (estantes
     dorados, columnas, cornisas y reflejo en el piso).
   - Libro abierto flotando en el centro: el libro permanece
     quieto y SOLO cambian las paginas.
   - Cada hoja se dobla de forma realista mientras gira.
   - Hojeado automatico + controles (anterior / pausa /
     siguiente), clic sobre el libro y flechas del teclado.
   - Respeta "prefers-reduced-motion".

   Requiere THREE (r158) cargado antes que este archivo.
   ========================================================== */

(() => {
    "use strict";

    // ------------------------------------------------------
    // 0. COMPROBACIONES INICIALES
    // ------------------------------------------------------

    const container = document.getElementById("canvas-container");

    if (!container) {
        console.error("No se encontro #canvas-container");
        return;
    }

    // Muestra el problema en pantalla (antes solo salia en la consola).
    function showProblem(message, detail) {

        container.innerHTML = "";

        const box = document.createElement("div");
        box.className = "webgl-error";

        const p = document.createElement("p");
        p.textContent = message;
        box.appendChild(p);

        if (detail) {
            const code = document.createElement("pre");
            code.textContent = String(detail);
            box.appendChild(code);
        }

        container.appendChild(box);
    }

    if (typeof THREE === "undefined") {
        console.error("Three.js no esta cargado.");
        showProblem(
            "No se pudo cargar Three.js (la libreria 3D). " +
            "Revisa tu conexion o desactiva el bloqueador de anuncios " +
            "y recarga con Ctrl+F5."
        );
        return;
    }

    if (container.dataset.initialized === "true") {
        return;
    }

    container.dataset.initialized = "true";

    try {

    const reduceMotion =
        window.matchMedia &&
        window.matchMedia("(prefers-reduced-motion: reduce)").matches;

    // ------------------------------------------------------
    // 1. CONFIGURACION (todo lo ajustable esta aqui)
    // ------------------------------------------------------

    const CFG = {

        // Estanteria curva
        shelf: {
            radius: 11,                                   // radio del arco
            halfArc: THREE.MathUtils.degToRad(62),        // mitad del angulo cubierto
            modules: 14,                                  // cuerpos de estanteria
            rows: 6,                                      // repisas con libros
            rowGap: 1.45,                                 // separacion entre repisas
            firstBoard: 0.35,                             // altura de la primera repisa
            depth: 0.92                                   // profundidad de repisa
        },

        // Libro
        book: {
            pageW: 1.5,                // ancho de cada pagina
            pageH: 2.1,                // alto de cada pagina
            segments: 22,              // segmentos para doblar la hoja
            sheets: 16,                // hojas que rotan en bucle
            leftMax: 7,                // hojas visibles a la izquierda
            sheetGap: 0.011,           // separacion entre hojas apiladas
            base: 0.012,               // altura de la primera hoja
            restAngle: 0.20,           // inclinacion de la pagina en reposo
            restCurve: 0.30,           // curvatura de la pagina en reposo
            curl: 1.25,                // cuanto se "arrastra" la punta al girar
            flipTime: 1.7,             // segundos que dura cada giro
            autoEvery: 3.6,            // segundos entre giros automaticos
            position: [0, 2.7, 0.5],   // posicion del libro en la escena
            tilt: 0.33                 // inclinacion hacia la camara
        },

        // Camara
        camera: {
            position: [0, 3.0, 8.0],
            target: [0, 3.3, 0]
        },

        // Paleta
        color: {
            background: 0x050b1c,
            floor: 0x08152f,
            gold: 0xd4af37,
            goldSoft: 0xc9a45b,
            wood: 0x14213f,
            panel: 0x0b1730,
            leather: 0x5a1420,
            pageEdge: 0xe7d7b0,
            books: [
                0x1e3a6e, 0x1e3a6e, 0x274a85, 0x16294f,      // azules
                0x7a1f2b, 0x8b2230, 0x6a1a24,                // vinos
                0xd9c08a, 0xc9a45b, 0xe6d3a3, 0xb8914a,      // dorados y crema
                0x2a2f3d                                     // gris azulado
            ]
        }
    };

    // ------------------------------------------------------
    // 2. UTILIDADES
    // ------------------------------------------------------

    // Generador pseudoaleatorio con semilla: la biblioteca se ve
    // igual en cada carga y el reflejo coincide con el original.
    function mulberry32(seed) {
        let a = seed >>> 0;
        return function () {
            a = (a + 0x6D2B79F5) | 0;
            let t = Math.imul(a ^ (a >>> 15), 1 | a);
            t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
            return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
        };
    }

    function smootherstep(t) {
        return t * t * t * (t * (t * 6 - 15) + 10);
    }

    function roman(n) {
        const r = ["I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X",
            "XI", "XII", "XIII", "XIV", "XV", "XVI", "XVII", "XVIII", "XIX", "XX"];
        return r[n] || String(n + 1);
    }

    function radialGlowTexture(inner, outer) {
        const c = document.createElement("canvas");
        c.width = c.height = 256;
        const ctx = c.getContext("2d");
        const g = ctx.createRadialGradient(128, 128, 0, 128, 128, 128);
        g.addColorStop(0, inner);
        g.addColorStop(0.45, outer);
        g.addColorStop(1, "rgba(0,0,0,0)");
        ctx.fillStyle = g;
        ctx.fillRect(0, 0, 256, 256);
        const tex = new THREE.CanvasTexture(c);
        tex.colorSpace = THREE.SRGBColorSpace;
        return tex;
    }

    // ------------------------------------------------------
    // 3. RENDERER, ESCENA Y CAMARA
    // ------------------------------------------------------

    let renderer;

    try {
        renderer = new THREE.WebGLRenderer({
            antialias: true,
            powerPreference: "high-performance"
        });
    } catch (error) {
        console.error("No se pudo iniciar WebGL:", error);
        container.innerHTML =
            '<p class="webgl-error">Tu navegador no pudo iniciar la escena 3D. ' +
            'Puedes continuar con el boton Explorar Biblioteca.</p>';
        return;
    }

    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    renderer.outputColorSpace = THREE.SRGBColorSpace;
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    renderer.toneMappingExposure = 1.12;
    renderer.domElement.style.display = "block";

    container.appendChild(renderer.domElement);

    const scene = new THREE.Scene();
    scene.background = new THREE.Color(CFG.color.background);
    scene.fog = new THREE.FogExp2(CFG.color.background, 0.016);

    const camera = new THREE.PerspectiveCamera(42, 1.8, 0.1, 120);
    const camBase = new THREE.Vector3(...CFG.camera.position);
    const camTarget = new THREE.Vector3(...CFG.camera.target);

    camera.position.copy(camBase);
    camera.lookAt(camTarget);

    // ------------------------------------------------------
    // 4. LUCES
    // ------------------------------------------------------

    scene.add(new THREE.HemisphereLight(0x9db4ff, 0x1b1426, 0.55));
    scene.add(new THREE.AmbientLight(0xffffff, 0.35));

    // Luz calida principal sobre el libro.
    const bookLight = new THREE.PointLight(0xffdca8, 140, 30, 2);
    bookLight.position.set(0, 5.6, 4.5);
    scene.add(bookLight);

    // Luces doradas laterales sobre las estanterias.
    [-8, 0, 8].forEach(x => {
        const l = new THREE.PointLight(0xd9a84e, 70, 26, 2);
        l.position.set(x, 7.5, -2.5);
        scene.add(l);
    });

    // ------------------------------------------------------
    // 5. MATERIALES COMPARTIDOS
    // ------------------------------------------------------

    const goldMat = new THREE.MeshStandardMaterial({
        color: CFG.color.gold,
        metalness: 0.85,
        roughness: 0.28,
        emissive: 0x4a3510,
        emissiveIntensity: 0.6
    });

    const woodMat = new THREE.MeshStandardMaterial({
        color: CFG.color.wood,
        roughness: 0.6,
        metalness: 0.15
    });

    const panelMat = new THREE.MeshStandardMaterial({
        color: CFG.color.panel,
        roughness: 0.85
    });

    const bookMat = new THREE.MeshStandardMaterial({
        color: 0xffffff,
        roughness: 0.6,
        metalness: 0.08
    });

    const bandMat = new THREE.MeshStandardMaterial({
        color: 0xe2bd62,
        metalness: 0.9,
        roughness: 0.25,
        emissive: 0x5a4210,
        emissiveIntensity: 0.7
    });

    // Tiras luminosas bajo cada repisa (no les afecta la luz).
    const glowStripMat = new THREE.MeshBasicMaterial({
        color: 0xffe9b8,
        toneMapped: false
    });

    // Geometrias unitarias: cada instancia solo cambia su escala.
    const unitBox = new THREE.BoxGeometry(1, 1, 1);
    const unitCylinder = new THREE.CylinderGeometry(0.06, 0.06, 1, 10);

    // ------------------------------------------------------
    // 6. BIBLIOTECA CURVA
    // ------------------------------------------------------

    function buildLibrary(seed) {

        const rnd = mulberry32(seed);

        const S = CFG.shelf;
        const R = S.radius;
        const step = (S.halfArc * 2) / S.modules;
        const modW = 2 * R * Math.sin(step / 2);
        const totalH = S.firstBoard + S.rows * S.rowGap + 0.12;

        const panels = [], boards = [], strips = [], glows = [];
        const pillars = [], books = [], bands = [];

        const yAxis = new THREE.Vector3(0, 1, 0);
        const qTmp = new THREE.Quaternion();
        const eTmp = new THREE.Euler();
        const vPos = new THREE.Vector3();
        const vScl = new THREE.Vector3();
        const local = new THREE.Matrix4();

        // Matriz de un cuerpo de estanteria sobre el arco.
        function arcMatrix(angle, radius) {
            const m = new THREE.Matrix4();
            m.compose(
                new THREE.Vector3(
                    radius * Math.sin(angle),
                    0,
                    -radius * Math.cos(angle)
                ),
                new THREE.Quaternion().setFromAxisAngle(yAxis, -angle),
                new THREE.Vector3(1, 1, 1)
            );
            return m;
        }

        // Agrega una instancia (posicion local, escala y giro en Z).
        function add(list, parent, px, py, pz, sx, sy, sz, rotZ, color) {
            eTmp.set(0, 0, rotZ || 0);
            qTmp.setFromEuler(eTmp);
            local.compose(vPos.set(px, py, pz), qTmp, vScl.set(sx, sy, sz));
            list.push({
                m: new THREE.Matrix4().multiplyMatrices(parent, local),
                color: color
            });
        }

        const palette = CFG.color.books;

        for (let k = 0; k < S.modules; k++) {

            const angle = -S.halfArc + step * (k + 0.5);
            const M = arcMatrix(angle, R);

            // Fondo del mueble.
            add(panels, M, 0, totalH / 2, 0.05, modW + 0.06, totalH, 0.1);

            // Repisas.
            for (let r = 0; r <= S.rows; r++) {

                const y = S.firstBoard + r * S.rowGap;

                add(boards, M, 0, y, S.depth / 2, modW + 0.03, 0.1, S.depth);

                // Borde dorado frontal.
                add(strips, M, 0, y + 0.055, S.depth - 0.01, modW, 0.025, 0.035);

                // Tira de luz bajo la repisa.
                if (r > 0) {
                    add(glows, M, 0, y - 0.06, S.depth - 0.07,
                        modW - 0.3, 0.016, 0.02);
                }
            }

            // Libros.
            for (let r = 0; r < S.rows; r++) {

                const shelfTop = S.firstBoard + r * S.rowGap + 0.05;

                let x = -modW / 2 + 0.12 + rnd() * 0.08;

                while (true) {

                    const w = 0.13 + rnd() * 0.2;

                    if (x + w > modW / 2 - 0.1) {
                        break;
                    }

                    const h = 0.72 + rnd() * 0.5;
                    const d = 0.5 + rnd() * 0.22;
                    const leans = rnd() < 0.05;
                    const cx = x + w / 2;
                    const frontZ = 0.14 + d;

                    add(
                        books, M,
                        cx, shelfTop + h / 2, 0.14 + d / 2,
                        w, h, d,
                        leans ? (rnd() - 0.5) * 0.35 : 0,
                        palette[Math.floor(rnd() * palette.length)]
                    );

                    // Franjas doradas en el lomo.
                    if (!leans && rnd() < 0.82) {
                        add(bands, M, cx, shelfTop + h * 0.8, frontZ + 0.004,
                            w * 0.9, 0.035, 0.012);
                        add(bands, M, cx, shelfTop + h * 0.2, frontZ + 0.004,
                            w * 0.9, 0.025, 0.012);
                    }

                    x += w + 0.012 + (rnd() < 0.08 ? rnd() * 0.18 : 0);
                }
            }
        }

        // Columnas doradas entre cuerpos.
        for (let k = 0; k <= S.modules; k++) {

            const angle = -S.halfArc + step * k;
            const M = arcMatrix(angle, R - S.depth + 0.04);
            const isEnd = k === 0 || k === S.modules;
            const thick = isEnd ? 2.4 : 1;

            add(pillars, M, 0, totalH / 2, 0, thick, totalH, thick);
        }

        // ---- Mallas instanciadas ----

        function instanced(list, geometry, material, withColor) {

            const mesh = new THREE.InstancedMesh(geometry, material, list.length);
            const c = new THREE.Color();

            list.forEach((item, i) => {
                mesh.setMatrixAt(i, item.m);
                if (withColor) {
                    mesh.setColorAt(i, c.setHex(item.color));
                }
            });

            mesh.instanceMatrix.needsUpdate = true;

            if (mesh.instanceColor) {
                mesh.instanceColor.needsUpdate = true;
            }

            // Las instancias estan repartidas por toda la escena.
            mesh.frustumCulled = false;

            return mesh;
        }

        const group = new THREE.Group();

        group.add(instanced(panels, unitBox, panelMat, false));
        group.add(instanced(boards, unitBox, woodMat, false));
        group.add(instanced(strips, unitBox, goldMat, false));
        group.add(instanced(glows, unitBox, glowStripMat, false));
        group.add(instanced(pillars, unitCylinder, goldMat, false));
        group.add(instanced(books, unitBox, bookMat, true));
        group.add(instanced(bands, unitBox, bandMat, false));

        // ---- Cornisas doradas curvas (arriba y en el zocalo) ----

        function arcBand(radius, y, tube) {

            const mesh = new THREE.Mesh(
                new THREE.TorusGeometry(radius, tube, 10, 180, S.halfArc * 2),
                goldMat
            );

            mesh.rotation.set(-Math.PI / 2, 0, Math.PI / 2 - S.halfArc);
            mesh.position.y = y;

            return mesh;
        }

        group.add(arcBand(R - S.depth / 2, totalH + 0.12, 0.09));
        group.add(arcBand(R - S.depth / 2, totalH + 0.42, 0.05));
        group.add(arcBand(R - S.depth / 2 + 0.1, 0.12, 0.07));

        return group;
    }

    const LIBRARY_SEED = 2026;

    const library = buildLibrary(LIBRARY_SEED);
    scene.add(library);

    // Reflejo: la misma biblioteca invertida bajo el piso.
    const reflection = buildLibrary(LIBRARY_SEED);
    reflection.scale.y = -1;
    scene.add(reflection);

    // ------------------------------------------------------
    // 7. PISO BRILLANTE Y RESPLANDOR
    // ------------------------------------------------------

    const floor = new THREE.Mesh(
        new THREE.CircleGeometry(14, 96),
        new THREE.MeshStandardMaterial({
            color: CFG.color.floor,
            roughness: 0.22,
            metalness: 0.55,
            transparent: true,
            opacity: 0.7
        })
    );

    floor.rotation.x = -Math.PI / 2;
    scene.add(floor);

    // Anillo dorado alrededor del libro.
    const ring = new THREE.Mesh(
        new THREE.RingGeometry(4.0, 4.06, 128),
        new THREE.MeshBasicMaterial({
            color: CFG.color.gold,
            transparent: true,
            opacity: 0.45,
            side: THREE.DoubleSide
        })
    );

    ring.rotation.x = -Math.PI / 2;
    ring.position.set(0, 0.02, 0.5);
    scene.add(ring);

    // Resplandor calido en el piso, bajo el libro.
    const floorGlow = new THREE.Mesh(
        new THREE.PlaneGeometry(10, 6),
        new THREE.MeshBasicMaterial({
            map: radialGlowTexture("rgba(255,214,140,0.55)", "rgba(214,160,70,0.16)"),
            transparent: true,
            blending: THREE.AdditiveBlending,
            depthWrite: false
        })
    );

    floorGlow.rotation.x = -Math.PI / 2;
    floorGlow.position.set(0, 0.03, 0.5);
    scene.add(floorGlow);

    // ------------------------------------------------------
    // 8. LIBRO: GRUPO, TAPAS Y BLOQUES DE PAGINAS
    // ------------------------------------------------------

    const B = CFG.book;
    const PW = B.pageW;
    const PH = B.pageH;
    const NS = B.segments;

    const bookGroup = new THREE.Group();

    bookGroup.position.set(...B.position);
    bookGroup.rotation.x = B.tilt;

    scene.add(bookGroup);

    // Resplandor detras del libro.
    const halo = new THREE.Sprite(
        new THREE.SpriteMaterial({
            map: radialGlowTexture("rgba(255,222,160,0.7)", "rgba(230,170,80,0.18)"),
            transparent: true,
            blending: THREE.AdditiveBlending,
            depthWrite: false
        })
    );

    halo.scale.set(9, 6, 1);
    halo.position.set(0, 0.3, -1.2);
    bookGroup.add(halo);

    // Tapa de cuero.
    const leatherMat = new THREE.MeshStandardMaterial({
        color: CFG.color.leather,
        roughness: 0.5,
        metalness: 0.12
    });

    const coverW = PW * 2 + 0.26;
    const coverD = PH + 0.26;

    const cover = new THREE.Mesh(
        new THREE.BoxGeometry(coverW, 0.16, coverD),
        leatherMat
    );

    cover.position.y = -0.28;
    bookGroup.add(cover);

    // Filete dorado sobre la tapa.
    [
        [coverW - 0.1, 0.014, 0, (coverD - 0.1) / 2],
        [coverW - 0.1, 0.014, 0, -(coverD - 0.1) / 2]
    ].forEach(([w, d, x, z]) => {
        const s = new THREE.Mesh(new THREE.BoxGeometry(w, 0.012, d), goldMat);
        s.position.set(x, -0.198, z);
        bookGroup.add(s);
    });

    [-(coverW - 0.1) / 2, (coverW - 0.1) / 2].forEach(x => {
        const s = new THREE.Mesh(
            new THREE.BoxGeometry(0.014, 0.012, coverD - 0.1),
            goldMat
        );
        s.position.set(x, -0.198, 0);
        bookGroup.add(s);
    });

    // Perfil de una pagina en reposo (se usa para los bloques).
    function restAngleAt(u, side) {
        return side > 0
            ? B.restAngle - B.restCurve * u
            : Math.PI - B.restAngle + B.restCurve * u;
    }

    function restProfile(side) {

        const pts = [];
        let x = 0;
        let y = 0;

        pts.push([0, 0]);

        for (let i = 0; i < NS; i++) {
            const a = restAngleAt((i + 0.5) / NS, side);
            x += Math.cos(a) * (PW / NS);
            y += Math.sin(a) * (PW / NS);
            pts.push([x, y]);
        }

        return pts;
    }

    // Bloque solido de paginas bajo las hojas animadas.
    const pageEdgeMat = new THREE.MeshStandardMaterial({
        color: CFG.color.pageEdge,
        roughness: 0.95
    });

    function pageBlock(side) {

        const pts = restProfile(side);
        const shape = new THREE.Shape();
        const bottom = -0.2;

        shape.moveTo(0, bottom);

        pts.forEach(p => shape.lineTo(p[0], p[1]));

        shape.lineTo(pts[pts.length - 1][0], bottom);
        shape.lineTo(0, bottom);

        const geo = new THREE.ExtrudeGeometry(shape, {
            depth: PH,
            bevelEnabled: false
        });

        // Centrar la profundidad en Z.
        geo.translate(0, 0, -PH / 2);

        return new THREE.Mesh(geo, pageEdgeMat);
    }

    bookGroup.add(pageBlock(1));
    bookGroup.add(pageBlock(-1));

    // ------------------------------------------------------
    // 9. TEXTURAS DE PAGINA (texto dibujado en canvas)
    // ------------------------------------------------------

    const TEXT_POOL = [
        "Una biblioteca es la memoria compartida de una comunidad.",
        "Cada libro abre una puerta hacia ideas que alguien decidió conservar para los demás.",
        "Aprender no es un acto solitario: crece cuando se comparte.",
        "En estas páginas viven los apuntes, los códigos y los proyectos de quienes nos precedieron.",
        "Quien consulta un recurso hoy, mañana lo mejora y lo devuelve a la comunidad.",
        "El conocimiento ordenado ahorra tiempo, evita errores y despierta nuevas preguntas.",
        "Todo gran proyecto empezó con una página en blanco y la curiosidad de alguien.",
        "Compartir un documento es sembrar una idea que otros harán florecer.",
        "La tecnología sirve mejor cuando está al servicio de las personas que aprenden.",
        "Explora con calma, compara las fuentes y construye tu propio criterio.",
        "Cada aporte, por pequeño que parezca, fortalece el acervo de todos.",
        "Los recursos de esta biblioteca están organizados para que encuentres lo que buscas.",
        "Detrás de cada archivo hay una persona que dedicó su tiempo a entender algo a fondo.",
        "Leer es conversar con quienes ya recorrieron el camino que vamos a emprender."
    ];

    const CHAPTERS = [
        "El acervo común",
        "Ideas compartidas",
        "Del código al saber",
        "Quienes aprenden",
        "Archivo y memoria",
        "Nuevas preguntas"
    ];

    function paintPage(canvas, num, isLeft) {

        const ctx = canvas.getContext("2d");
        const w = canvas.width;
        const h = canvas.height;
        const rng = mulberry32(num * 7919 + 13);

        // Papel.
        const paper = ctx.createLinearGradient(0, 0, 0, h);
        paper.addColorStop(0, "#f7edd5");
        paper.addColorStop(1, "#eedfbd");
        ctx.fillStyle = paper;
        ctx.fillRect(0, 0, w, h);

        // Fibras del papel.
        for (let i = 0; i < 260; i++) {
            ctx.fillStyle = "rgba(120,90,40," + (0.02 + rng() * 0.04) + ")";
            ctx.fillRect(rng() * w, rng() * h, 1 + rng() * 2, 1 + rng() * 2);
        }

        // Sombra del lomo (hacia el centro del libro).
        const g1 = ctx.createLinearGradient(
            isLeft ? w : 0, 0,
            isLeft ? w - 120 : 120, 0
        );
        g1.addColorStop(0, "rgba(80,52,18,0.55)");
        g1.addColorStop(1, "rgba(80,52,18,0)");
        ctx.fillStyle = g1;
        ctx.fillRect(0, 0, w, h);

        // Borde exterior algo mas oscuro.
        const g2 = ctx.createLinearGradient(
            isLeft ? 0 : w, 0,
            isLeft ? 38 : w - 38, 0
        );
        g2.addColorStop(0, "rgba(120,90,40,0.2)");
        g2.addColorStop(1, "rgba(120,90,40,0)");
        ctx.fillStyle = g2;
        ctx.fillRect(0, 0, w, h);

        // Margenes: mas ancho el lado del lomo.
        const x0 = isLeft ? 46 : 72;
        const x1 = w - (isLeft ? 72 : 46);

        // Encabezado corrido.
        const chapter = Math.floor((num - 1) / 8);

        ctx.fillStyle = "#7a5a2c";
        ctx.font = '600 15px "Cinzel", Georgia, serif';
        ctx.textAlign = isLeft ? "left" : "right";
        ctx.fillText(
            isLeft ? "Comunidad Digital" : CHAPTERS[chapter % CHAPTERS.length],
            isLeft ? x0 : x1,
            56
        );

        ctx.strokeStyle = "rgba(122,90,44,0.5)";
        ctx.lineWidth = 1;
        ctx.beginPath();
        ctx.moveTo(x0, 68);
        ctx.lineTo(x1, 68);
        ctx.stroke();

        // Cuerpo del texto.
        let y = 112;
        const lineH = 23;
        const maxY = h - 78;

        // Titulo de capitulo al inicio de cada bloque de 8 paginas.
        if ((num - 1) % 8 === 0) {

            ctx.textAlign = "center";
            ctx.fillStyle = "#6a4c22";
            ctx.font = '600 30px "Cinzel", Georgia, serif';
            ctx.fillText(roman(chapter), (x0 + x1) / 2, y + 22);

            ctx.font = 'italic 19px Georgia, serif';
            ctx.fillText(CHAPTERS[chapter % CHAPTERS.length], (x0 + x1) / 2, y + 56);

            ctx.strokeStyle = "rgba(122,90,44,0.6)";
            ctx.beginPath();
            ctx.moveTo((x0 + x1) / 2 - 50, y + 74);
            ctx.lineTo((x0 + x1) / 2 + 50, y + 74);
            ctx.stroke();

            y += 112;
        }

        ctx.textAlign = "left";
        ctx.fillStyle = "#4a3a22";
        ctx.font = '16px Georgia, "Times New Roman", serif';

        // Parrafos armados con frases del conjunto.
        const start = (num * 5) % TEXT_POOL.length;
        const paragraphs = [];

        for (let p = 0; p < 4; p++) {
            let text = "";
            for (let s = 0; s < 3 + (p % 2); s++) {
                text += TEXT_POOL[(start + p * 3 + s) % TEXT_POOL.length] + " ";
            }
            paragraphs.push(text.trim());
        }

        for (const paragraph of paragraphs) {

            const words = paragraph.split(" ");
            let line = "";
            let first = true;

            for (let i = 0; i < words.length; i++) {

                const test = line ? line + " " + words[i] : words[i];
                const limit = (x1 - x0) - (first ? 22 : 0);

                if (ctx.measureText(test).width > limit && line) {

                    if (y > maxY) {
                        break;
                    }

                    ctx.fillText(line, x0 + (first ? 22 : 0), y);

                    y += lineH;
                    line = words[i];
                    first = false;

                } else {
                    line = test;
                }
            }

            if (line && y <= maxY) {
                ctx.fillText(line, x0 + (first ? 22 : 0), y);
                y += lineH;
            }

            if (y > maxY) {
                break;
            }
        }

        // Numero de pagina.
        ctx.textAlign = "center";
        ctx.fillStyle = "#7a5a2c";
        ctx.font = 'italic 15px Georgia, serif';
        ctx.fillText(String(num), (x0 + x1) / 2, h - 38);
    }

    // ------------------------------------------------------
    // 10. HOJAS ANIMADAS
    // ------------------------------------------------------

    const maxAniso = Math.min(renderer.capabilities.getMaxAnisotropy(), 8);

    function makeTexture(canvas, mirror) {

        const tex = new THREE.CanvasTexture(canvas);

        tex.colorSpace = THREE.SRGBColorSpace;
        tex.anisotropy = maxAniso;

        // El reverso se ve espejado desde arriba: se corrige aqui.
        if (mirror) {
            tex.wrapS = THREE.RepeatWrapping;
            tex.repeat.x = -1;
            tex.offset.x = 1;
        }

        return tex;
    }

    function pageMaterial(tex, side) {

        return new THREE.MeshStandardMaterial({
            map: tex,
            side: side,
            roughness: 0.9,
            metalness: 0,
            emissive: 0xffffff,
            emissiveMap: tex,
            emissiveIntensity: 0.28
        });
    }

    const sheets = [];
    const rightStack = [];   // [0] = fondo, ultimo = hoja superior
    const leftStack = [];

    for (let i = 0; i < B.sheets; i++) {

        const canvasFront = document.createElement("canvas");
        const canvasBack = document.createElement("canvas");

        canvasFront.width = canvasBack.width = 512;
        canvasFront.height = canvasBack.height = 700;

        const geometry = new THREE.PlaneGeometry(PW, PH, NS, 1);

        const texFront = makeTexture(canvasFront, false);
        const texBack = makeTexture(canvasBack, true);

        const front = new THREE.Mesh(geometry, pageMaterial(texFront, THREE.FrontSide));
        const back = new THREE.Mesh(geometry, pageMaterial(texBack, THREE.BackSide));

        front.frustumCulled = false;
        back.frustumCulled = false;

        bookGroup.add(front);
        bookGroup.add(back);

        const sheet = {
            geometry,
            canvasFront, canvasBack,
            texFront, texBack,
            frontNum: i * 2 + 1,
            backNum: i * 2 + 2,
            e: 0,           // 0 = a la derecha, 1 = a la izquierda
            y: 0,
            dirty: true,
            flip: null
        };

        sheets.push(sheet);
    }

    function paintSheet(sheet) {

        paintPage(sheet.canvasFront, sheet.frontNum, false);
        paintPage(sheet.canvasBack, sheet.backNum, true);

        sheet.texFront.needsUpdate = true;
        sheet.texBack.needsUpdate = true;
    }

    // Reparto inicial: 3 hojas a la izquierda, el resto a la derecha.
    const INITIAL_LEFT = 3;

    sheets.forEach((s, i) => {
        if (i < INITIAL_LEFT) {
            s.e = 1;
            leftStack.push(s);
        }
    });

    for (let i = sheets.length - 1; i >= INITIAL_LEFT; i--) {
        rightStack.push(sheets[i]);
    }

    function targetY(sheet) {

        const li = leftStack.indexOf(sheet);

        if (li >= 0) {
            return B.base + li * B.sheetGap;
        }

        const ri = rightStack.indexOf(sheet);

        return B.base + Math.max(ri, 0) * B.sheetGap;
    }

    sheets.forEach(s => {
        s.y = targetY(s);
        paintSheet(s);
    });

    // Cuando las fuentes web terminan de cargar, repintar los textos.
    if (document.fonts && document.fonts.ready) {
        document.fonts.ready.then(() => sheets.forEach(paintSheet));
    }

    // ------------------------------------------------------
    // 11. FORMA DE LA HOJA (se dobla mientras gira)
    // ------------------------------------------------------

    const xs = new Float32Array(NS + 1);
    const ys = new Float32Array(NS + 1);

    // e: 0 = reposo derecho, 1 = reposo izquierdo.
    function computeProfile(e) {

        const swing = Math.sin(Math.PI * e);

        let x = 0;
        let y = 0;

        xs[0] = 0;
        ys[0] = 0;

        for (let i = 0; i < NS; i++) {

            const u = (i + 0.5) / NS;

            const angle =
                (1 - e) * restAngleAt(u, 1) +
                e * restAngleAt(u, -1) -
                B.curl * swing * Math.pow(u, 1.15);

            x += Math.cos(angle) * (PW / NS);
            y += Math.sin(angle) * (PW / NS);

            xs[i + 1] = x;
            ys[i + 1] = y;
        }
    }

    function updateSheetGeometry(sheet, e, rootY) {

        computeProfile(e);

        const pos = sheet.geometry.attributes.position;

        // Fila 0 = lado lejano (Z negativo), fila 1 = lado cercano.
        for (let ix = 0; ix <= NS; ix++) {
            pos.setXYZ(ix, xs[ix], ys[ix] + rootY, -PH / 2);
            pos.setXYZ(ix + NS + 1, xs[ix], ys[ix] + rootY, PH / 2);
        }

        pos.needsUpdate = true;

        sheet.geometry.computeVertexNormals();
    }

    // ------------------------------------------------------
    // 12. LOGICA DE GIROS (bucle infinito de hojas)
    // ------------------------------------------------------

    let flipping = null;
    let queued = 0;

    function startFlip(direction) {

        if (flipping) {
            return false;
        }

        let sheet;

        if (direction > 0) {

            sheet = rightStack.pop();

            if (!sheet) {
                return false;
            }

            sheet.flip = {
                dir: 1,
                p: 0,
                fromY: sheet.y,
                toY: B.base + leftStack.length * B.sheetGap
            };

        } else {

            sheet = leftStack.pop();

            if (!sheet) {
                return false;
            }

            sheet.flip = {
                dir: -1,
                p: 0,
                fromY: sheet.y,
                toY: B.base + rightStack.length * B.sheetGap
            };
        }

        flipping = sheet;

        return true;
    }

    function finishFlip(sheet) {

        const f = sheet.flip;

        sheet.y = f.toY;
        sheet.flip = null;
        sheet.dirty = true;
        flipping = null;

        if (f.dir > 0) {

            sheet.e = 1;
            leftStack.push(sheet);

            // Recicla la hoja mas antigua: pasa al fondo de la pila
            // derecha con paginas nuevas y el libro nunca se acaba.
            if (leftStack.length > B.leftMax) {

                const old = leftStack.shift();
                const highest = Math.max(...sheets.map(s => s.backNum));

                old.e = 0;
                old.frontNum = highest + 1;
                old.backNum = highest + 2;
                old.dirty = true;

                paintSheet(old);
                rightStack.unshift(old);
            }

        } else {

            sheet.e = 0;
            rightStack.push(sheet);
        }

        updateIndicator();

        if (queued > 0) {
            queued--;
            startFlip(lastQueuedDirection);
        }
    }

    let lastQueuedDirection = 1;

    function requestFlip(direction) {

        if (!startFlip(direction)) {

            // Si ya hay un giro en curso, se recuerda uno mas.
            if (flipping && queued < 1) {
                queued++;
                lastQueuedDirection = direction;
            }
        }

        autoTimer = 0;
    }

    function updateSheets(delta) {

        const smoothing = 1 - Math.exp(-delta * 10);

        sheets.forEach(sheet => {

            if (sheet.flip) {

                const f = sheet.flip;

                f.p = Math.min(f.p + delta / B.flipTime, 1);

                const eased = smootherstep(f.p);
                const e = f.dir > 0 ? eased : 1 - eased;
                const rootY = f.fromY + (f.toY - f.fromY) * eased;

                sheet.y = rootY;

                updateSheetGeometry(sheet, e, rootY);

                if (f.p >= 1) {
                    finishFlip(sheet);
                }

                return;
            }

            const ty = targetY(sheet);

            if (Math.abs(ty - sheet.y) > 0.00001) {
                sheet.y += (ty - sheet.y) * smoothing;
                sheet.dirty = true;
            }

            if (sheet.dirty) {
                updateSheetGeometry(sheet, sheet.e, sheet.y);
                sheet.dirty = false;
            }
        });
    }

    // ------------------------------------------------------
    // 13. CONTROLES DE LA INTERFAZ
    // ------------------------------------------------------

    let playing = !reduceMotion;
    let autoTimer = 0;

    const statusEl = document.getElementById("book-status");
    const toggleBtn = document.querySelector('[data-book-action="toggle"]');

    function updateIndicator() {

        if (!statusEl) {
            return;
        }

        const left = leftStack[leftStack.length - 1];
        const right = rightStack[rightStack.length - 1];

        statusEl.textContent = left
            ? "Páginas " + left.backNum + " y " + right.frontNum
            : "Página " + right.frontNum;
    }

    function setPlaying(value) {

        playing = value;
        autoTimer = 0;

        if (toggleBtn) {
            toggleBtn.setAttribute("aria-pressed", String(!value));
            toggleBtn.setAttribute(
                "aria-label",
                value ? "Pausar hojeado" : "Reanudar hojeado"
            );
        }
    }

    document.querySelectorAll("[data-book-action]").forEach(button => {

        button.addEventListener("click", () => {

            const action = button.dataset.bookAction;

            if (action === "next") {
                requestFlip(1);
            } else if (action === "prev") {
                requestFlip(-1);
            } else if (action === "toggle") {
                setPlaying(!playing);
            }
        });
    });

    // Teclado: flechas izquierda / derecha.
    window.addEventListener("keydown", event => {

        const tag = (event.target && event.target.tagName) || "";

        if (/INPUT|TEXTAREA|SELECT/.test(tag) || event.altKey || event.ctrlKey || event.metaKey) {
            return;
        }

        if (event.key === "ArrowRight") {
            requestFlip(1);
        } else if (event.key === "ArrowLeft") {
            requestFlip(-1);
        }
    });

    setPlaying(playing);
    updateIndicator();

    // ------------------------------------------------------
    // 14. CLIC SOBRE EL LIBRO (mitad derecha = siguiente)
    // ------------------------------------------------------

    const hitBox = new THREE.Mesh(
        new THREE.BoxGeometry(PW * 2 + 0.3, 0.9, PH + 0.3),
        new THREE.MeshBasicMaterial({ visible: false })
    );

    hitBox.position.y = 0.1;
    bookGroup.add(hitBox);

    const raycaster = new THREE.Raycaster();
    const ndc = new THREE.Vector2();

    function pickBook(event) {

        const rect = renderer.domElement.getBoundingClientRect();

        ndc.set(
            ((event.clientX - rect.left) / rect.width) * 2 - 1,
            -((event.clientY - rect.top) / rect.height) * 2 + 1
        );

        raycaster.setFromCamera(ndc, camera);

        const hits = raycaster.intersectObject(hitBox, false);

        if (!hits.length) {
            return null;
        }

        return bookGroup.worldToLocal(hits[0].point.clone());
    }

    renderer.domElement.addEventListener("click", event => {

        const p = pickBook(event);

        if (p) {
            requestFlip(p.x >= 0 ? 1 : -1);
        }
    });

    // Parallax suave con el puntero + cursor sobre el libro.
    const pointer = { x: 0, y: 0, sx: 0, sy: 0 };

    renderer.domElement.addEventListener("pointermove", event => {

        const rect = renderer.domElement.getBoundingClientRect();

        pointer.x = ((event.clientX - rect.left) / rect.width) * 2 - 1;
        pointer.y = ((event.clientY - rect.top) / rect.height) * 2 - 1;

        renderer.domElement.style.cursor = pickBook(event) ? "pointer" : "default";
    });

    // ------------------------------------------------------
    // 15. POLVO DORADO FLOTANTE
    // ------------------------------------------------------

    const DUST = 140;
    const dustPos = new Float32Array(DUST * 3);
    const dustRnd = mulberry32(77);

    for (let i = 0; i < DUST; i++) {
        dustPos[i * 3] = (dustRnd() - 0.5) * 14;
        dustPos[i * 3 + 1] = 0.5 + dustRnd() * 8;
        dustPos[i * 3 + 2] = -3 + dustRnd() * 9;
    }

    const dustGeo = new THREE.BufferGeometry();

    dustGeo.setAttribute("position", new THREE.BufferAttribute(dustPos, 3));

    const dust = new THREE.Points(
        dustGeo,
        new THREE.PointsMaterial({
            color: 0xffd994,
            size: 0.05,
            transparent: true,
            opacity: 0.55,
            blending: THREE.AdditiveBlending,
            depthWrite: false
        })
    );

    dust.frustumCulled = false;
    scene.add(dust);

    function updateDust(delta) {

        for (let i = 0; i < DUST; i++) {

            dustPos[i * 3 + 1] += delta * (0.06 + (i % 5) * 0.012);

            if (dustPos[i * 3 + 1] > 9) {
                dustPos[i * 3 + 1] = 0.4;
            }
        }

        dustGeo.attributes.position.needsUpdate = true;
    }

    // ------------------------------------------------------
    // 16. AJUSTE DE TAMANO (responsive)
    // ------------------------------------------------------

    function resizeScene() {

        const width = container.clientWidth;
        const height = container.clientHeight;

        if (!width || !height) {
            return;
        }

        const aspect = width / height;

        // Campo de vision: en pantallas angostas se abre para que
        // la biblioteca curva siga viendose completa.
        const fov = THREE.MathUtils.clamp(
            THREE.MathUtils.radToDeg(2 * Math.atan(0.74 / aspect)),
            42,
            78
        );

        camera.fov = fov;
        camera.aspect = aspect;
        camera.updateProjectionMatrix();

        renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
        renderer.setSize(width, height);

        // En pantallas verticales el libro crece para no verse diminuto.
        bookGroup.scale.setScalar(
            THREE.MathUtils.clamp(1 + (1.7 - aspect) * 0.75, 1, 2.1)
        );
    }

    if (typeof ResizeObserver !== "undefined") {
        new ResizeObserver(resizeScene).observe(container);
    }

    window.addEventListener("resize", resizeScene);

    // ------------------------------------------------------
    // 17. BUCLE PRINCIPAL
    // ------------------------------------------------------

    const clock = new THREE.Clock();
    let elapsed = 0;

    function animate() {

        requestAnimationFrame(animate);

        const delta = Math.min(clock.getDelta(), 0.05);

        elapsed += delta;

        // El libro solo flota un poco: no cambia de forma.
        if (!reduceMotion) {
            bookGroup.position.y = B.position[1] + Math.sin(elapsed * 1.1) * 0.04;
            bookGroup.rotation.y = Math.sin(elapsed * 0.35) * 0.03;
        }

        // Camara con parallax muy suave.
        if (!reduceMotion) {

            pointer.sx += (pointer.x - pointer.sx) * 0.04;
            pointer.sy += (pointer.y - pointer.sy) * 0.04;

            camera.position.set(
                camBase.x + pointer.sx * 0.6,
                camBase.y - pointer.sy * 0.25,
                camBase.z
            );

            camera.lookAt(camTarget);

            updateDust(delta);
        }

        // Hojeado automatico.
        if (playing) {

            autoTimer += delta;

            if (autoTimer >= B.autoEvery && !flipping) {
                requestFlip(1);
            }
        }

        updateSheets(delta);

        renderer.render(scene, camera);
    }

    // ------------------------------------------------------
    // 18. INICIO
    // ------------------------------------------------------

    resizeScene();
    animate();

    container.dataset.ready = "true";

    console.log("Comunidad Digital: biblioteca 3D iniciada correctamente.");

    } catch (error) {

        console.error("Comunidad Digital: error en la escena 3D", error);

        showProblem(
            "La escena 3D encontro un error. Copia este mensaje:",
            (error && error.stack) || error
        );
    }

})();