import { esc } from "./utils.js";

const tags = new Map([
  ["b", "b"],
  ["i", "i"],
  ["u", "u"],
  ["s", "s"],
  ["pre", "pre"],
  ["code", "code"],
]);
export function rich(nodes, fallback, full = false) {
  if (!Array.isArray(nodes)) return esc(fallback);
  return nodes
    .map((node) => {
      if (typeof node === "string") return esc(node);
      const inner = rich(node.children, "", full);
      const tag = tags.get(node.kind);
      if (tag && (tag !== "pre" || full))
        return "<" + tag + ">" + inner + "</" + tag + ">";
      if (node.kind === "link" && /^https?:\/\//i.test(node.href)) {
        return full
          ? '<a href="' +
              esc(node.href) +
              '" rel="noopener noreferrer" target="_blank">' +
              inner +
              "</a>"
          : '<span class="post-link">' + inner + "</span>";
      }
      if (node.kind === "spoiler") {
        return full
          ? '<button class="spoiler" aria-label="Показать скрытый текст">' +
              rich(node.children, "", false) +
              "</button>"
          : '<span class="spoiler">' + inner + "</span>";
      }
      return inner;
    })
    .join("");
}
