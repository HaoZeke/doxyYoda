/**
 * W3C WebMCP read-only tool registration for doxyYoda documentation pages.
 * Keep in sync with the copy embedded in src/html/header.html.
 */
function resolveModelContext(nav, doc, win) {
  if (nav && nav.modelContext) return nav.modelContext;
  if (doc && doc.modelContext) return doc.modelContext;
  if (win && win.toolManager) return win.toolManager;
  return null;
}

function buildDoxyYodaTools(doc, loc) {
  function clean(raw) {
    return String(raw || "").replace(/\s+/g, " ").trim();
  }
  function meta(name) {
    if (!doc || !doc.querySelector) return "";
    var el = doc.querySelector('meta[name="' + name + '"]');
    return el ? clean(el.getAttribute("content")) : "";
  }
  function linkHref(rel) {
    if (!doc || !doc.querySelector) return "";
    var el = doc.querySelector('link[rel="' + rel + '"]');
    return el ? el.href || el.getAttribute("href") || "" : "";
  }
  function overview() {
    var href = (loc && loc.href) || "";
    var origin = (loc && loc.origin) || "";
    var h1 = doc && doc.querySelector ? doc.querySelector("h1, .headertitle .title") : null;
    return {
      title: clean(doc && doc.title),
      heading: h1 ? clean(h1.textContent) : "",
      description: meta("description"),
      url: href,
      canonical: linkHref("canonical") || href,
      summary_txt: linkHref("alternate") || (origin ? origin + "/llms.txt" : "llms.txt"),
      agent_skills:
        linkHref("service-doc") ||
        (origin ? origin + "/.well-known/agent-skills/index.json" : ".well-known/agent-skills/index.json")
    };
  }
  function listPages(limit) {
    var maxItems = typeof limit === "number" && limit > 0 ? Math.min(limit, 200) : 50;
    var seen = Object.create(null);
    var pages = [];
    if (!doc || !doc.querySelectorAll || !loc || !loc.href) {
      return { total: 0, pages: pages };
    }
    var anchors = doc.querySelectorAll("#nav-tree a[href], #main-menu a[href], .tabs a[href], .tablist a[href]");
    for (var i = 0; i < anchors.length && pages.length < maxItems; i++) {
      var a = anchors[i];
      var raw = a.getAttribute("href") || "";
      if (!raw || raw.charAt(0) === "#" || /^(?:mailto:|javascript:)/i.test(raw)) continue;
      var parsed;
      try {
        parsed = new URL(raw, loc.href);
      } catch (_e) {
        continue;
      }
      if (loc.origin && parsed.origin !== loc.origin) continue;
      var key = parsed.origin + parsed.pathname;
      if (seen[key]) continue;
      seen[key] = true;
      var label = clean(a.textContent);
      if (!label) continue;
      pages.push({ title: label, url: parsed.href });
    }
    return { total: pages.length, pages: pages };
  }
  function currentSections() {
    var sections = [];
    var href = (loc && loc.href) || "";
    var base = href.split("#")[0];
    if (!doc || !doc.querySelectorAll) {
      return { url: href, sections: sections };
    }
    var heads = doc.querySelectorAll("#doc-content .contents h1, #doc-content .contents h2, #doc-content .contents h3");
    for (var i = 0; i < heads.length; i++) {
      var h = heads[i];
      var id = h.id || "";
      if (!id && h.querySelector) {
        var inner = h.querySelector("a[id]");
        if (inner && inner.id) id = inner.id;
      }
      var text = clean(h.textContent);
      if (!text) continue;
      sections.push({
        level: Number(String(h.tagName || "H2").slice(1)) || 2,
        title: text,
        id: id,
        url: id && base ? base + "#" + id : href
      });
    }
    return { url: href, sections: sections };
  }
  return [
    {
      name: "get_documentation_overview",
      description: "Return title, description, canonical URL, summary manifest, and Agent Skills manifest URL for this Doxygen site.",
      annotations: { readOnlyHint: true },
      inputSchema: { type: "object", properties: {}, additionalProperties: false },
      execute: function () {
        return overview();
      }
    },
    {
      name: "list_documentation_pages",
      description: "List same-origin Doxygen navigation pages discovered in the current documentation site.",
      annotations: { readOnlyHint: true },
      inputSchema: {
        type: "object",
        properties: {
          limit: {
            type: "integer",
            minimum: 1,
            maximum: 200,
            description: "Maximum number of pages to return (default 50)."
          }
        },
        additionalProperties: false
      },
      execute: function (args) {
        var limit = args && typeof args.limit === "number" ? args.limit : 50;
        return listPages(limit);
      }
    },
    {
      name: "get_current_page_sections",
      description: "Return the heading outline and anchor IDs for the current Doxygen documentation page.",
      annotations: { readOnlyHint: true },
      inputSchema: { type: "object", properties: {}, additionalProperties: false },
      execute: function () {
        return currentSections();
      }
    }
  ];
}

function registerDoxyYodaWebMcp(nav, doc, win, loc) {
  var ctx = resolveModelContext(nav, doc, win);
  if (!ctx) return null;
  var tools = buildDoxyYodaTools(doc, loc);
  var controller = typeof AbortController === "function" ? new AbortController() : null;
  var opts = controller ? { signal: controller.signal } : undefined;
  var unregisters = [];
  if (typeof ctx.registerTool === "function") {
    for (var i = 0; i < tools.length; i++) {
      try {
        var handle = opts ? ctx.registerTool(tools[i], opts) : ctx.registerTool(tools[i]);
        if (typeof handle === "function") unregisters.push(handle);
        else if (handle && typeof handle.unregister === "function") {
          unregisters.push(handle.unregister.bind(handle));
        }
      } catch (_e) {
        /* ignore host-specific registration limits */
      }
    }
  } else if (typeof ctx.provideContext === "function") {
    try {
      ctx.provideContext({ tools: tools });
    } catch (_e) {
      /* ignore */
    }
  }
  function teardown() {
    if (controller) {
      try { controller.abort(); } catch (_e) { /* ignore */ }
    }
    for (var k = 0; k < unregisters.length; k++) {
      try { unregisters[k](); } catch (_e) { /* ignore */ }
    }
    if (typeof ctx.unregisterTool === "function") {
      for (var m = 0; m < tools.length; m++) {
        try { ctx.unregisterTool(tools[m].name); } catch (_e) { /* ignore */ }
      }
    }
  }
  if (win && typeof win.addEventListener === "function") {
    win.addEventListener("pagehide", teardown, { once: true });
  }
  return teardown;
}

if (typeof module !== "undefined" && module.exports) {
  module.exports = {
    resolveModelContext: resolveModelContext,
    buildDoxyYodaTools: buildDoxyYodaTools,
    registerDoxyYodaWebMcp: registerDoxyYodaWebMcp
  };
}
if (typeof window !== "undefined") {
  window.doxyYodaWebMcp = {
    resolveModelContext: resolveModelContext,
    buildDoxyYodaTools: buildDoxyYodaTools,
    registerDoxyYodaWebMcp: registerDoxyYodaWebMcp
  };
}
