/**
 * Pure theme preference resolution used by doxyYoda header boot logic.
 * Keep in sync with the copy embedded in src/html/header.html.
 *
 * localStorage is per origin. On file:// it is either blocked or a new
 * origin for every file, so a choice stored only there does not survive
 * navigation. The page URL query doxyYoda-theme does.
 *
 * @param {string|null|undefined} stored  value of localStorage 'doxyYoda-theme'
 * @param {boolean} prefersDark           matchMedia('(prefers-color-scheme: dark)')
 * @returns {'dark'|'light'}
 */
function resolveThemePreference(stored, prefersDark) {
  if (stored === "dark") return "dark";
  if (stored === "light") return "light";
  return prefersDark ? "dark" : "light";
}

/**
 * Next theme after a toggle click.
 * @param {boolean} currentlyDark
 * @returns {'dark'|'light'}
 */
function nextThemeAfterToggle(currentlyDark) {
  return currentlyDark ? "light" : "dark";
}

/**
 * Whether the page is painted dark.
 * html.dark and html.dark-mode set the dark tokens on their own, so they
 * win over a leftover light class. With neither class, the sheet paints
 * dark only for prefers-color-scheme: dark on :root:not(.light). Treating
 * "no class" as light made the first click add dark onto a page that was
 * already painted dark, so the visible switch waited for a later click.
 * @param {boolean} hasDark
 * @param {boolean} hasDarkMode
 * @param {boolean} hasLight
 * @param {boolean} prefersDark
 * @returns {boolean}
 */
function paintedIsDark(hasDark, hasDarkMode, hasLight, prefersDark) {
  if (hasDark || hasDarkMode) return true;
  if (hasLight) return false;
  return !!prefersDark;
}

var THEME_QUERY = "doxyYoda-theme";

/**
 * @param {string} search  location.search, with or without the leading ?
 * @returns {'dark'|'light'|null}
 */
function themeFromSearch(search) {
  var text = typeof search === "string" ? search : "";
  if (text.charAt(0) === "?") text = text.slice(1);
  if (!text) return null;
  var parts = text.split("&");
  for (var i = 0; i < parts.length; i++) {
    var pair = parts[i].split("=");
    var value = "";
    if (pair.length > 1) {
      try {
        value = decodeURIComponent(pair.slice(1).join("="));
      } catch (e) {
        continue;
      }
    }
    if (pair[0] === THEME_QUERY && (value === "dark" || value === "light")) return value;
  }
  return null;
}

/**
 * Search after a toggle click. An existing doxyYoda-theme pair is rewritten
 * so a reload follows the choice. A search with no such pair is unchanged.
 * @param {string} search
 * @param {string} theme
 * @returns {string}
 */
function searchAfterToggle(search, theme) {
  var text = typeof search === "string" ? search : "";
  if (theme !== "dark" && theme !== "light") return text;
  var q = text.charAt(0) === "?" ? text.slice(1) : text;
  if (!q) return text;
  var parts = q.split("&");
  var changed = false;
  for (var i = 0; i < parts.length; i++) {
    if (parts[i].split("=")[0] !== THEME_QUERY) continue;
    var next = THEME_QUERY + "=" + theme;
    if (parts[i] !== next) {
      parts[i] = next;
      changed = true;
    }
  }
  if (!changed) return text;
  return "?" + parts.join("&");
}

/**
 * Theme to paint at boot.
 * An explicit query wins everywhere. file:// ignores localStorage, and so
 * does a throw (private mode, or Chrome blocking file:// storage).
 * @param {string} protocol
 * @param {string} search
 * @param {string|null|undefined} stored
 * @param {boolean} storageThrew
 * @param {boolean} prefersDark
 * @returns {'dark'|'light'}
 */
function themeForPage(protocol, search, stored, storageThrew, prefersDark) {
  var query = themeFromSearch(search);
  if (query) return query;
  var storedOk = !storageThrew && protocol !== "file:" ? stored : null;
  return resolveThemePreference(storedOk, prefersDark);
}

/**
 * file:// cannot share localStorage across its files. A thrown getItem
 * cannot share it either. Those pages carry the choice on the link query.
 * @param {string} protocol
 * @param {boolean} storageThrew
 * @returns {boolean}
 */
function needsThemeCarry(protocol, storageThrew) {
  return protocol === "file:" || !!storageThrew;
}

/**
 * @param {string} theme
 * @returns {{dark: boolean, darkMode: boolean, light: boolean}}
 */
function classesForTheme(theme) {
  var dark = theme === "dark";
  return { dark: dark, darkMode: dark, light: !dark };
}

/**
 * Same-document link with the theme query set.
 * Returns null for empty, hash-only, scheme-relative, mailto, javascript,
 * or another protocol. Leading and trailing C0 controls and spaces are
 * stripped, as the URL parser does, then every tab, LF and CR is removed.
 * A backslash counts as a slash for a scheme-relative href.
 * @param {string|null|undefined} href
 * @param {string} theme
 * @param {string} baseHref
 * @returns {string|null}
 */
function hrefWithTheme(href, theme, baseHref) {
  if (theme !== "dark" && theme !== "light") return null;
  if (href == null) return null;
  var raw = String(href).replace(/^[\u0000-\u0020]+|[\u0000-\u0020]+$/g, "").replace(/[\t\n\r]/g, "");
  if (!raw || raw.charAt(0) === "#") return null;
  if (/^[\\/]{2}/.test(raw)) return null;
  if (/^(?:mailto:|javascript:)/i.test(raw)) return null;
  if (/^[a-z][a-z0-9+.-]*:/i.test(raw)) {
    var abs;
    var base;
    try {
      abs = new URL(raw);
      base = new URL(baseHref);
    } catch (e) {
      return null;
    }
    if (abs.protocol !== base.protocol) return null;
    if (abs.protocol !== "file:" && abs.origin !== base.origin) return null;
    abs.searchParams.set(THEME_QUERY, theme);
    return abs.href;
  }
  var hash = "";
  var hi = raw.indexOf("#");
  if (hi >= 0) {
    hash = raw.slice(hi);
    raw = raw.slice(0, hi);
  }
  var path = raw;
  var q = "";
  var qi = raw.indexOf("?");
  if (qi >= 0) {
    path = raw.slice(0, qi);
    q = raw.slice(qi + 1);
  }
  var params = new URLSearchParams(q);
  params.set(THEME_QUERY, theme);
  var qs = params.toString();
  return path + (qs ? "?" + qs : "") + hash;
}

if (typeof module !== "undefined" && module.exports) {
  module.exports = {
    resolveThemePreference: resolveThemePreference,
    nextThemeAfterToggle: nextThemeAfterToggle,
    paintedIsDark: paintedIsDark,
    themeFromSearch: themeFromSearch,
    searchAfterToggle: searchAfterToggle,
    themeForPage: themeForPage,
    needsThemeCarry: needsThemeCarry,
    classesForTheme: classesForTheme,
    hrefWithTheme: hrefWithTheme
  };
}
if (typeof window !== "undefined") {
  window.doxyYodaThemePref = {
    resolveThemePreference: resolveThemePreference,
    nextThemeAfterToggle: nextThemeAfterToggle,
    paintedIsDark: paintedIsDark,
    themeFromSearch: themeFromSearch,
    searchAfterToggle: searchAfterToggle,
    themeForPage: themeForPage,
    needsThemeCarry: needsThemeCarry,
    classesForTheme: classesForTheme,
    hrefWithTheme: hrefWithTheme
  };
}
