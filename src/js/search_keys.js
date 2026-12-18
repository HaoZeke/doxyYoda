/**
 * Search-field keyboard action for the doxyYoda header.
 * Keep in sync with the copy embedded in src/html/header.html.
 *
 * @param {string} key
 * @param {boolean} metaOrCtrl
 * @param {string} targetTag
 * @param {boolean} isEditable
 * @returns {'focus'|null}
 */
function searchKeyAction(key, metaOrCtrl, targetTag, isEditable) {
  if (isEditable) return null;
  var tag = targetTag == null ? "" : String(targetTag).toUpperCase();
  if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") return null;
  if (key === "/" || (metaOrCtrl && (key === "k" || key === "K"))) return "focus";
  return null;
}

if (typeof module !== "undefined" && module.exports) {
  module.exports = {
    searchKeyAction: searchKeyAction
  };
}
if (typeof window !== "undefined") {
  window.doxyYodaSearchKeys = {
    searchKeyAction: searchKeyAction
  };
}
