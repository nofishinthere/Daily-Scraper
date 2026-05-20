/**
 * Element selector script injected into the target page.
 * Communication with Python via console.log("__SCRAPER__:...").
 *
 * Usage:
 *   - Hover: blue dashed border + tooltip showing tag/class/text preview
 *   - Click: select element (red solid border)
 *   - Enter: confirm selection, send candidates to Python
 *   - Esc: cancel, exit selection mode
 */

(function () {
    if (window.__scraperActive) return;
    window.__scraperActive = true;

    // ----- DOM Elements -----
    const overlay = document.createElement("div");
    overlay.id = "__scraper_overlay";
    const style = document.createElement("style");
    style.textContent = `
        #__scraper_overlay { position:fixed;pointer-events:none;z-index:2147483646;border:2px dashed #3b82f6;border-radius:2px;transition:all .08s ease;display:none; }
        #__scraper_tooltip { position:fixed;z-index:2147483647;background:#1e293b;color:#f1f5f9;font:12px/1.4 monospace;padding:6px 10px;border-radius:6px;max-width:420px;pointer-events:none;display:none;box-shadow:0 4px 12px rgba(0,0,0,.3); }
        #__scraper_bar { position:fixed;bottom:20px;left:50%;transform:translateX(-50%);z-index:2147483647;background:#1e293b;color:#f1f5f9;font:13px/1.5 system-ui,sans-serif;padding:12px 24px;border-radius:12px;display:flex;gap:16px;align-items:center;box-shadow:0 8px 24px rgba(0,0,0,.4); }
        #__scraper_bar kbd { background:#334155;padding:2px 8px;border-radius:4px;font-family:monospace;font-size:12px; }
        #__scraper_bar .sel-info { color:#94a3b8;max-width:300px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap; }
    `;
    document.head.appendChild(style);

    const tooltip = document.createElement("div");
    tooltip.id = "__scraper_tooltip";
    document.body.appendChild(overlay);
    document.body.appendChild(tooltip);

    // ----- State -----
    let selectedElement = null;
    let selectedContainer = null;
    let hoveredElement = null;

    // ----- Helpers -----
    function rect(el) { return el.getBoundingClientRect(); }

    function moveOverlay(el) {
        const r = rect(el);
        overlay.style.display = "block";
        overlay.style.top = r.top + "px";
        overlay.style.left = r.left + "px";
        overlay.style.width = r.width + "px";
        overlay.style.height = r.height + "px";
    }

    function moveTooltip(x, y, html) {
        tooltip.style.display = "block";
        tooltip.innerHTML = html;
        const tw = tooltip.offsetWidth;
        const th = tooltip.offsetHeight;
        let tx = x + 12, ty = y - th - 8;
        if (tx + tw > window.innerWidth) tx = x - tw - 12;
        if (ty < 0) ty = y + 20;
        tooltip.style.left = tx + "px";
        tooltip.style.top = ty + "px";
    }

    function describeElement(el) {
        const tag = el.tagName.toLowerCase();
        const id = el.id ? `#${el.id}` : "";
        const cls = el.className && typeof el.className === "string"
            ? "." + el.className.trim().split(/\s+/).slice(0, 2).join(".")
            : "";
        const txt = (el.textContent || "").trim().slice(0, 50).replace(/\s+/g, " ");
        const attrs = [];
        for (const a of ["data-track", "data-module", "data-testid", "itemprop", "aria-label"]) {
            const v = el.getAttribute(a);
            if (v) attrs.push(`${a}="${v}"`);
        }
        return {
            tag,
            id,
            cls,
            text: txt,
            attrs: attrs.join(" "),
            full: `${tag}${id}${cls}` + (attrs.length ? ` [${attrs}]` : ""),
        };
    }

    // ----- Generate candidate selectors -----
    function generateCandidates(el) {
        const candidates = [];
        const tag = el.tagName.toLowerCase();

        // Strategy 1: data-* attributes (most stable)
        for (const attr of el.attributes || []) {
            if (attr.name.startsWith("data-") && attr.name.length > 5) {
                candidates.push(`[${attr.name}="${attr.value}"]`);
            }
        }

        // Strategy 2: id (if stable-looking)
        if (el.id && !/\d{6,}/.test(el.id) && el.id.length < 30) {
            candidates.push(`#${el.id}`);
        }

        // Strategy 3: unique class combos
        if (el.classList && el.classList.length) {
            const classes = Array.from(el.classList).filter(
                c => !c.match(/^\d/) && c.length > 2 && !c.includes(":")
            );
            if (classes.length >= 1) {
                candidates.push(`${tag}.${classes[0]}`);
            }
            if (classes.length >= 2) {
                candidates.push(`${tag}.${classes[0]}.${classes[1]}`);
            }
        }

        // Strategy 4: itemscope/itemprop
        const itemprop = el.getAttribute("itemprop");
        if (itemprop) {
            candidates.push(`[itemprop="${itemprop}"]`);
        }

        // Strategy 5: aria-label
        const ariaLabel = el.getAttribute("aria-label");
        if (ariaLabel && ariaLabel.length < 60) {
            candidates.push(`[aria-label="${ariaLabel}"]`);
        }

        // Score and filter
        const scored = [];
        for (const sel of candidates) {
            let score = 0;
            let count = 0;
            try {
                count = document.querySelectorAll(sel).length;
            } catch (e) { continue; }

            if (count === 1) score += 40;
            else if (count <= 5) score += 20;
            else continue; // too many matches

            if (sel.startsWith("[data-")) score += 30;
            if (sel.startsWith("[aria-")) score += 20;
            if (sel.startsWith("[itemprop")) score += 20;

            const semantic = /^(h[1-6]|article|time|nav|main|header|footer|section|aside)/;
            if (semantic.test(tag)) score += 15;

            if (!sel.includes(":nth-child") && sel.split(">").length <= 3) score += 10;

            scored.push({ selector: sel, score, count });
        }

        scored.sort((a, b) => b.score - a.score);
        return scored.slice(0, 8);
    }

    // ----- Detect container -----
    function detectContainer(el) {
        let current = el.parentElement;
        let depth = 0;
        while (current && current !== document.body && depth < 6) {
            const children = Array.from(current.children);
            // Group children by tag + first class
            const groups = {};
            for (const child of children) {
                const key = child.tagName + (child.classList[0] ? "." + child.classList[0] : "");
                groups[key] = (groups[key] || 0) + 1;
            }
            for (const [key, count] of Object.entries(groups)) {
                if (count >= 2) {
                    return { element: current, tag: current.tagName.toLowerCase(), key, count };
                }
            }
            current = current.parentElement;
            depth++;
        }
        return null;
    }

    // ----- Control bar -----
    const bar = document.createElement("div");
    bar.id = "__scraper_bar";
    bar.innerHTML = `
        <span style="font-weight:600;">&#x1F4CC; Select Mode</span>
        <span class="sel-info" id="__scraper_sel_info">Hover over an element...</span>
        <span><kbd>Click</kbd> select &nbsp; <kbd>&#x23CE;</kbd> confirm &nbsp; <kbd>Esc</kbd> cancel</span>
    `;
    document.body.appendChild(bar);

    function updateBar(text) {
        const info = document.getElementById("__scraper_sel_info");
        if (info) info.textContent = text;
    }

    // ----- Event handlers -----
    document.addEventListener("mousemove", (e) => {
        const el = document.elementFromPoint(e.clientX, e.clientY);
        if (!el || el === overlay || el === tooltip || el === bar ||
            el.closest("#__scraper_bar") || el.closest("#__scraper_tooltip")) {
            return;
        }
        if (el === hoveredElement) return;
        hoveredElement = el;

        moveOverlay(el);
        overlay.style.borderColor = "#3b82f6";
        overlay.style.borderStyle = "dashed";

        const desc = describeElement(el);
        const candidates = generateCandidates(el);
        let html = `<div style="font-weight:600;margin-bottom:2px;">${desc.full}</div>`;
        html += `<div style="color:#94a3b8;">"${desc.text}"</div>`;
        if (candidates.length > 0) {
            html += `<div style="margin-top:4px;font-size:11px;color:#60a5fa;">`;
            html += candidates.slice(0, 3).map(c =>
                `${c.selector.replace(/</g,'&lt;')} <span style="color:#94a3b8;">(${c.count})</span>`
            ).join("<br>");
            html += `</div>`;
        }
        moveTooltip(e.clientX, e.clientY, html);
    });

    document.addEventListener("click", (e) => {
        if (e.target.closest("#__scraper_bar")) return;
        e.preventDefault();
        e.stopPropagation();

        const el = document.elementFromPoint(e.clientX, e.clientY);
        if (!el || el === overlay || el === tooltip || el === bar) return;

        selectedElement = el;
        overlay.style.borderColor = "#ef4444";
        overlay.style.borderStyle = "solid";

        const desc = describeElement(el);
        const candidates = generateCandidates(el);
        const container = detectContainer(el);

        let msg = `Selected: ${desc.full}\nText: "${desc.text}"\nCandidates:`;
        for (const c of candidates) {
            msg += `\n  [${c.score}] ${c.selector} (${c.count} match${c.count>1?'es':''})`;
        }
        if (container) {
            selectedContainer = container.element;
            msg += `\n\nContainer detected: <${container.tag}> with ${container.count} similar children`;
        } else {
            msg += `\n\nNo repeating container detected nearby.`;
        }

        updateBar(desc.full + ' — "' + desc.text.slice(0, 40) + '"');
        console.log("__SCRAPER__:SELECTION:" + JSON.stringify({
            tag: desc.tag,
            id: desc.id,
            className: el.className && typeof el.className === "string" ? el.className : "",
            text: desc.text,
            candidates: candidates.map(c => ({ selector: c.selector, score: c.score, count: c.count })),
            container: container ? {
                tag: container.tag,
                className: container.element.className && typeof container.element.className === "string"
                    ? container.element.className : "",
                id: container.element.id || "",
                count: container.count,
            } : null,
        }));

        return false;
    }, true);

    document.addEventListener("keydown", (e) => {
        if (e.key === "Escape") {
            cleanup();
            console.log("__SCRAPER__:CANCEL:{}");
        }
        if (e.key === "Enter" && selectedElement) {
            const desc = describeElement(selectedElement);
            const candidates = generateCandidates(selectedElement);
            const container = detectContainer(selectedElement);

            console.log("__SCRAPER__:CONFIRM:" + JSON.stringify({
                tag: desc.tag,
                id: desc.id,
                className: selectedElement.className && typeof selectedElement.className === "string"
                    ? selectedElement.className : "",
                text: desc.text,
                candidates: candidates.map(c => ({ selector: c.selector, score: c.score, count: c.count })),
                container: container ? {
                    tag: container.tag,
                    className: container.element.className && typeof container.element.className === "string"
                        ? container.element.className : "",
                    id: container.element.id || "",
                    count: container.count,
                } : null,
            }));

            cleanup();
        }
    });

    function cleanup() {
        window.__scraperActive = false;
        [overlay, tooltip, bar].forEach(el => el.remove());
        style.remove();
    }
})();
