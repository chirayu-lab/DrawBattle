(function () {
    const palettes = [
        { hair: "#49314f", skin: "#ffd29b", dark: "#25233a", outfit: "#7959ed", accent: "#ffc93c", cheek: "#ef7f83", bg: "#eee8ff" },
        { hair: "#3d5960", skin: "#e9ae83", dark: "#262c40", outfit: "#32a887", accent: "#ff7a93", cheek: "#d97474", bg: "#def5e9" },
        { hair: "#844c37", skin: "#f5c5a1", dark: "#30263d", outfit: "#ed6d72", accent: "#59b8ec", cheek: "#e88982", bg: "#ffe7df" },
        { hair: "#59452f", skin: "#bd805f", dark: "#28243a", outfit: "#3181b4", accent: "#ffd35b", cheek: "#d27667", bg: "#dff2ff" }
    ];
    const sprites = [
        ["....H..H....", "...HH..HH...", "..HHHHHHHH..", ".HHHHHHHHHH.", "HHHHHHHHHHHH", "HHSSHHHHSSHH", "HHSSSDDSSSHH", "HHSSSSSSSSHH", ".HHHSSSSHHH.", "..HHHOOHHH..", "...HH..HH...", "....H..H...."],
        ["....HHHH....", "..HHHHHHHH..", ".HHHHHHHHHH.", "HHHHHHHHHHHH", "HHSSHHHHSSHH", "HHSSSDDSSSHH", "HHSSSSSSSSHH", ".HHHSSSSHHH.", "..HHHDDHHH..", "...HHHHHH...", "....HHHH....", "............"],
        ["...OO..OO...", "..OOOOOOOO..", "..HHH..HHH..", ".HHHHHHHHHH.", "HHHHHHHHHHHH", "HHSSHHHHSSHH", "HHSSDDSDSSHH", "HHSSSSSSSSHH", "HHHSSCCSSHHH", "..HHHHHHHH..", "...HH..HH...", "............"],
        ["...OO..OO...", "..HHH..HHH..", "..HHHHHHHH..", ".HHHHHHHHHH.", "HHHHHHHHHHHH", "HHSSHHHHSSHH", "HHSSSDDSSSHH", "HHHHHHHHHHHH", ".HHHHHHHHHH.", "..HHHOOHHH..", "...HH..HH...", "............"],
        ["....H..H....", "....H..H....", "...HH..HH...", "...HH..HH...", "..HHHHHHHH..", ".HHHHHHHHHH.", "HHHHHHHHHHHH", "HHSSHHHHSSHH", "HHSSDDSDSSHH", "HHSSSSSSSSHH", ".HHHCSSCHHH.", "..HHHHHHHH.."],
        ["...A....A...", "...AA..AA...", "....HHHH....", "..HHHHHHHH..", ".HHHHHHHHHH.", "HHHOOSSOOHHH", "HHHDDHHDDHHH", "HHHHHHHHHHHH", ".HHSSSSSSHH.", "..HHHHHHHH..", "...HH..HH...", "............"],
        ["....HHHH....", "...HHHHHH...", "..HHHHHHHH..", ".HHHHHHHHHH.", "HHHHHHHHHHHH", "HHSSHHHHSSHH", "HHHHSDDSHHHH", "HHHSSSSSSHHH", "HHSSSSSSSSHH", "HHSSSSSSSSHH", ".HHHSSSSHHH.", "..OO....OO.."],
        [".....HH.....", "....HHHH....", "...HHHHHH...", "..HHHHHHHH..", ".HHHHHHHHHH.", "HHHHHHHHHHHH", "HHHSSSSSSHHH", "HHSSSDDSSSHH", "HHSSSSSSSSHH", ".HHHHHHHHHH.", "..HHHHHHHH..", "...HH..HH..."],
        ["....AA......", "....AA......", "...HHHHHH...", "..HHHHHHHH..", ".HHHHHHHHHH.", "HHHHHHHHHHHH", "HHSSHHHHSSHH", "HHSSDDSDSSHH", "HHSSSSSSSSHH", ".HHHSSSSHHH.", "..HHHHHHHH..", "...HH..HH..."],
        ["...A....A...", "..AA....AA..", "...HHHHHH...", "..HHHHHHHH..", ".HHHHHHHHHH.", "HHHHHHHHHHHH", "HHSSHHHHSSHH", "HHSSDDSDSSHH", "HHSSSSSSSSHH", ".HHHSSSSHHH.", "..HHHHHHHH..", "...HH..HH..."]
    ];
    const spriteNames = ["Fox", "Bear", "Frog", "Owl", "Rabbit", "Bee", "Penguin", "Dinosaur", "Unicorn", "Dragon"];
    const animalNames = {
        "🦊": "Fox", "🐼": "Panda", "🐸": "Frog", "🐙": "Octopus",
        "🦄": "Unicorn", "🐯": "Tiger", "🐵": "Monkey", "🐧": "Penguin",
        "🦁": "Lion", "🐰": "Rabbit", "🐨": "Koala", "🐲": "Dragon",
        "🦉": "Owl", "🐝": "Bee", "🐳": "Whale", "🦖": "Dinosaur"
    };
    const catStyles = [
        { name: "Ginger", bg: "#fff0d6", fur: "#ef9551", shade: "#a84d35", light: "#ffd39a", ear: "#d56f78", eyes: "#4b9d7e", collar: "#7855cc" },
        { name: "Midnight", bg: "#e5e8ff", fur: "#545778", shade: "#292b48", light: "#969ac6", ear: "#bd82c7", eyes: "#67cbb2", collar: "#ffc94d" },
        { name: "Cream", bg: "#e5f6ef", fur: "#e9cda0", shade: "#a87c55", light: "#fff0cf", ear: "#df8b9b", eyes: "#468f9e", collar: "#54b99b" },
        { name: "Lavender", bg: "#f2e7ff", fur: "#a17cdd", shade: "#59428d", light: "#d1bafa", ear: "#eb91b2", eyes: "#f0bf50", collar: "#4ebfae" }
    ];
    const cache = new Map();
    const catCache = new Map();

    function avatarURL(id) {
        if (cache.has(id)) return cache.get(id);
        const match = /^pixel-(\d{2})$/.exec(id || "");
        const index = match ? Number(match[1]) - 1 : 0;
        const palette = palettes[Math.floor(index / sprites.length) % palettes.length];
        const sprite = sprites[index % sprites.length];
        const colors = {
            H: palette.hair,
            S: palette.skin,
            D: palette.dark,
            O: palette.outfit,
            A: palette.accent,
            C: palette.cheek
        };
        const pixels = sprite.map((row, y) => Array.from(row, (pixel, x) =>
            colors[pixel] ? `<rect x="${x + 2}" y="${y + 2}" width="1" height="1" fill="${colors[pixel]}"/>` : ""
        ).join("")).join("");
        const svg = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16" shape-rendering="crispEdges"><rect width="16" height="16" rx="3" fill="${palette.bg}"/><rect x="1" y="1" width="1" height="1" fill="${palette.accent}"/><rect x="14" y="14" width="1" height="1" fill="${palette.accent}"/>${pixels}</svg>`;
        const url = `data:image/svg+xml,${encodeURIComponent(svg)}`;
        cache.set(id, url);
        return url;
    }

    function catAvatarURL(id) {
        if (catCache.has(id)) return catCache.get(id);
        const index = Number((/^cat3d-(\d{2})$/.exec(id) || [])[1]) - 1;
        const cat = catStyles[index];
        const svg = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">
<defs>
<linearGradient id="fur" x1="0" y1="0" x2="1" y2="1"><stop stop-color="${cat.light}"/><stop offset=".48" stop-color="${cat.fur}"/><stop offset="1" stop-color="${cat.shade}"/></linearGradient>
<linearGradient id="innerEar" x1="0" y1="0" x2="0" y2="1"><stop stop-color="${cat.light}"/><stop offset="1" stop-color="${cat.ear}"/></linearGradient>
<radialGradient id="backdrop" cx=".35" cy=".25"><stop stop-color="#fff"/><stop offset="1" stop-color="${cat.bg}"/></radialGradient>
<linearGradient id="eye" x1="0" y1="0" x2="0" y2="1"><stop stop-color="#fff"/><stop offset="1" stop-color="${cat.eyes}"/></linearGradient>
<filter id="lift" x="-20%" y="-20%" width="140%" height="155%"><feDropShadow dx="0" dy="2" stdDeviation="2" flood-color="${cat.shade}" flood-opacity=".32"/></filter>
</defs>
<rect width="64" height="64" rx="16" fill="url(#backdrop)"/>
<ellipse cx="32" cy="57" rx="19" ry="3" fill="${cat.shade}" opacity=".16"/>
<path d="M11 29 14 12q.5-4 4-2l11 10q3-1 6 0l11-10q3.5-2 4 2l3 17q4 6 3 14-2 15-24 16Q10 57 8 43q-1-8 3-14Z" fill="url(#fur)" stroke="${cat.shade}" stroke-width="1.5" filter="url(#lift)"/>
<path d="m17 16 8 7-6 2Z" fill="url(#innerEar)"/><path d="m47 16-8 7 6 2Z" fill="url(#innerEar)"/>
<ellipse cx="23" cy="36" rx="5" ry="6.5" fill="url(#eye)"/><ellipse cx="41" cy="36" rx="5" ry="6.5" fill="url(#eye)"/>
<ellipse cx="24" cy="36" rx="1.6" ry="4.3" fill="${cat.shade}"/><ellipse cx="40" cy="36" rx="1.6" ry="4.3" fill="${cat.shade}"/>
<circle cx="23" cy="34" r="1.2" fill="#fff"/><circle cx="41" cy="34" r="1.2" fill="#fff"/>
<ellipse cx="27" cy="44" rx="7" ry="5" fill="${cat.light}" opacity=".95"/><ellipse cx="37" cy="44" rx="7" ry="5" fill="${cat.light}" opacity=".95"/>
<path d="m29 42 3-2 3 2-3 3Z" fill="${cat.ear}"/><path d="M32 45q-1 4-4 3m4-3q1 4 4 3" fill="none" stroke="${cat.shade}" stroke-width="1.5" stroke-linecap="round"/>
<path d="M11 43 4 41m8 6-7 1m48-5 7-2m-8 6 7 1" fill="none" stroke="${cat.shade}" stroke-width="1.2" stroke-linecap="round" opacity=".8"/>
<path d="M17 51q15 9 30 0l-2 5q-13 7-26 0Z" fill="${cat.collar}"/><circle cx="32" cy="57" r="2.5" fill="#ffd45c" stroke="${cat.shade}" stroke-width=".8"/>
<path d="M18 29q3-7 9-7" fill="none" stroke="#fff" stroke-width="2" stroke-linecap="round" opacity=".38"/>
</svg>`;
        const url = `data:image/svg+xml,${encodeURIComponent(svg)}`;
        catCache.set(id, url);
        return url;
    }

    window.pixelAvatarURL = avatarURL;
    window.isPixelAvatar = (id) => /^pixel-\d{2}$/.test(id || "");
    window.pixelAvatarName = (id) => {
        const match = /^pixel-(\d{2})$/.exec(id || "");
        const catMatch = /^cat3d-(\d{2})$/.exec(id || "");
        if (catMatch) return `3D ${catStyles[Number(catMatch[1]) - 1].name} Cat`;
        if (!match) return animalNames[id] || "Avatar";
        const index = Number(match[1]) - 1;
        return `Pixel ${spriteNames[index % sprites.length]} ${String(index + 1).padStart(2, "0")}`;
    };
    window.renderPlayerAvatar = (container, id) => {
        container.replaceChildren();
        if (window.isPixelAvatar(id) || /^cat3d-\d{2}$/.test(id || "")) {
            const image = document.createElement("img");
            image.src = window.isPixelAvatar(id) ? avatarURL(id) : catAvatarURL(id);
            if (/^cat3d-\d{2}$/.test(id || "")) image.className = "cat3d-avatar";
            image.alt = "";
            image.setAttribute("aria-hidden", "true");
            container.appendChild(image);
        } else {
            container.textContent = id || "🙂";
        }
    };

    document.querySelectorAll("[data-pixel-avatar]").forEach((container) => {
        const id = container.dataset.pixelAvatar;
        const image = document.createElement("img");
        image.src = avatarURL(id);
        image.alt = "";
        image.setAttribute("aria-hidden", "true");
        container.appendChild(image);
    });
})();
