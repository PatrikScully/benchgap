/* A table's scroll box that can be extended (the matrix, the calibration grids). The box is at most a
   screen tall; a button, shown if the table does not fit, gives it the window's width and the table's
   full height. Extended, the page scrolls the rows: the header row is moved along, and a bar at the
   bottom of the screen holds the sideways scrollbar and the button that collapses it again. */
import { html, ref } from "./vendor/lit-html.js";
import { hideTip } from "./tip.js";
import { EASE, reduceMotion, perFrame } from "./ui.js";

const GAP = 8;   // px between the top bar and a box collapsed while its rows were scrolled past

// wrap: the template of the box (class xt-box) with the table in it; onView: called when the part of
// an extended table in view changes
export const extendBox = (wrap, onView = () => {}) => html`<div class="xt"><div class="xt-top" hidden><button type="button" class="chip xt-btn" aria-expanded="false">Extend table</button></div>
  ${wrap}<div class="xt-foot" hidden ${ref((foot) => foot && init(foot, onView))}><div class="xt-bar"><div></div></div><button type="button" class="chip xt-btn" aria-expanded="true">Collapse</button></div></div>`;

const topbarH = () => document.querySelector(".topbar").offsetHeight;
const isExtended = (wrap) => wrap.parentElement.classList.contains("open");
// an extended box's top in the window; its parent's, which the animation does not move
const extendedTop = (wrap) => wrap.parentElement.getBoundingClientRect().top;
// the part of the table in view: how far it is scrolled, and the height it is seen through
export const viewOf = (wrap) => (isExtended(wrap) ? { top: -extendedTop(wrap), height: innerHeight } : { top: wrap.scrollTop, height: wrap.clientHeight });

// each box's { measure, follow }. One observer watches the sizes of all boxes and of the window: one
// per box would keep the pages that were left in memory
const boxes = new WeakMap();
const openBoxes = document.getElementsByClassName("xt open");
const each = (what) => { for (const box of openBoxes) boxes.get(box)[what](); };
const followAll = perFrame(() => each("follow"));
addEventListener("scroll", followAll, { passive: true });
addEventListener("resize", followAll);
const sizes = new ResizeObserver((entries) => {
  if (entries.some((e) => e.target === document.documentElement)) each("measure");
  for (const box of new Set(entries.map((e) => e.target.closest(".xt")))) boxes.get(box)?.measure();
});
sizes.observe(document.documentElement);

function init(foot, onView) {
  const box = foot.parentElement;
  if (boxes.has(box)) return;   // drawn again: the elements, and their state, are kept
  const wrap = box.querySelector(".xt-box"), topRow = box.querySelector(".xt-top"), bar = foot.querySelector(".xt-bar");
  const openBtn = topRow.querySelector("button"), closeBtn = foot.querySelector("button");
  // the rows scrolled past in an extended box: how far its top is above the top bar's lower edge
  const past = () => Math.max(0, topbarH() - extendedTop(wrap));

  // the header row goes with the page's scroll
  const follow = () => {
    const head = wrap.querySelector("thead");
    if (head) head.style.transform = isExtended(wrap) ? `translateY(${Math.min(past(), Math.max(0, wrap.offsetHeight - 2 * head.offsetHeight))}px)` : "";
    onView();
  };
  // the button or the bar, as the table's size and the window's need
  const fit = () => {
    const open = isExtended(wrap);
    if (open) box.style.setProperty("--win-w", document.documentElement.clientWidth + "px");
    const wide = wrap.scrollWidth > wrap.clientWidth + 1;
    topRow.hidden = open || (!wide && wrap.scrollHeight <= wrap.clientHeight + 1);
    foot.hidden = !open;
    if (!open) return;
    bar.firstElementChild.style.width = wrap.scrollWidth + "px";
    bar.style.visibility = wide ? "" : "hidden";
    bar.scrollLeft = wrap.scrollLeft;
  };
  const measure = () => { fit(); if (isExtended(wrap)) follow(); };
  boxes.set(box, { measure, follow });

  // The collapsed box's place: where it is in the window, and the rows scrolled past in it (y).
  let btnH = 0;   // the height of the button's row above it
  const collapsed = () => {
    const { left, top, width, height } = wrap.getBoundingClientRect();
    btnH = top - extendedTop(wrap);
    return { left, top, width, height, y: wrap.scrollTop };
  };
  // the place an extended box will collapse to: worked out, as laying a big table out to see takes long
  const willCollapse = () => {
    const { left, width } = box.parentElement.getBoundingClientRect(), full = wrap.offsetHeight, gone = past();
    const most = parseFloat(getComputedStyle(bar).maxHeight);   // the bar has the box's (style.css)
    const wide = wrap.scrollWidth > width + 1, needs = full + (wide ? bar.offsetHeight - 1 : 0), height = Math.min(most, needs);
    return { left, width, height, y: Math.min(gone, needs - height),
      top: gone > 0 ? topbarH() + GAP : extendedTop(wrap) + (wide || full > most ? btnH : 0) };
  };

  // extends or collapses the box; the rows in view stay in view. place: the collapsed box's
  const set = (open, place) => {
    box.classList.toggle("open", open);
    fit();
    if (!open) {
      scrollBy({ top: wrap.getBoundingClientRect().top - place.top, behavior: "instant" });
      wrap.scrollTop = place.y;
    } else if (place.y > 0) scrollBy({ top: extendedTop(wrap) - topbarH() + place.y, behavior: "instant" });
    follow();
  };
  // Both ways the animation plays on the extended box: its clip grows from the collapsed box's edges
  // to the window's (or shrinks back), while it slides between the two places.
  const play = (place, open) => {
    const { left, width, height } = wrap.getBoundingClientRect(), top = extendedTop(wrap);
    const small = { transform: `translate(${place.left - left}px, ${place.top - top - place.y}px)`,
      clipPath: `inset(${place.y}px ${Math.max(0, width - place.width)}px ${Math.max(0, height - place.y - place.height)}px 0 round var(--radius))` };
    // only as far as the window shows: to a tall table's full height, it would be over in a frame
    const large = { transform: "none", clipPath: `inset(${past()}px 0 ${Math.max(0, height + top - innerHeight)}px 0 round var(--radius))` };
    const timing = { duration: 380, easing: EASE, fill: "forwards" };
    const fade = foot.animate([{ opacity: open ? 0 : 1 }, { opacity: open ? 1 : 0 }], timing);
    const move = wrap.animate(open ? [small, large] : [large, small], timing);
    return move.finished.catch(() => {}).then(() => { move.cancel(); fade.cancel(); });   // swap() may have cancelled it
  };
  let closing = false;
  const toggle = async (open) => {
    if (closing) return;
    hideTip();
    wrap.getAnimations().forEach((a) => a.cancel());
    const animated = !reduceMotion.matches, place = open ? collapsed() : willCollapse();
    if (animated && !open) {
      closing = true;
      await play(place, false);
      closing = false;
      if (!wrap.isConnected) return;   // its page was left
    }
    set(open, place);
    if (animated && open) play(place, true);
    else if (animated) topRow.animate([{ opacity: 0 }, { opacity: 1 }], 200);
    (open ? closeBtn : openBtn).focus({ preventScroll: true });
  };
  openBtn.addEventListener("click", () => toggle(true));
  closeBtn.addEventListener("click", () => toggle(false));
  wrap.addEventListener("scroll", () => { if (isExtended(wrap)) bar.scrollLeft = wrap.scrollLeft; }, { passive: true });
  bar.addEventListener("scroll", () => { wrap.scrollLeft = bar.scrollLeft; }, { passive: true });
  // the table changes size, or is another one (swap())
  const watch = () => { for (const el of [wrap, ...wrap.children]) sizes.observe(el); };
  new MutationObserver(watch).observe(wrap, { childList: true });
  watch();
}
