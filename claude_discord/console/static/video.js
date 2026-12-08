// Video ideas: threads the triage model (or a person) marked as worth recording, under the
// "video-idea" tag. Opening that tag lists them with the working title and talking points the
// model wrote, so the list itself is the shot list; tapping a row opens the source thread.
// Loaded before app.js (rowNode and drawerParts call it).
"use strict";

window.ConsoleVideo = (() => {
  const TAG = "video-idea";
  const VIEW = `tag:${TAG}`;
  const ja = () => document.documentElement.lang === "ja";
  const L = () => ja()
    ? { chip: "🎬 動画撮影ネタ", ai: "AI が判定（タグを外すと、AI はもう付けません）", memo: "🎬 撮影メモ" }
    : { chip: "🎬 Video idea", ai: "Set by AI (remove the tag and AI will not add it again)", memo: "🎬 Recording notes" };

  // The row's tag chip: the video tag by name, marked when the model set it.
  function chip(item, tag) {
    if (tag !== TAG) return null;
    const byAi = (item.tags_by_ai || []).includes(TAG);
    return h("span", { class: "tag label video-tag" + (byAi ? " ai" : ""),
      title: byAi ? L().ai : `tag:${TAG}`, text: L().chip });
  }

  function memo(item, cls) {
    const idea = item.video_idea;
    if (!idea || !idea.title) return null;
    return h("div", { class: cls },
      h("div", { class: "video-title", text: `🎬 ${idea.title}` }),
      (idea.points || []).length
        ? h("ol", { class: "video-points" }, ...idea.points.map((p) => h("li", { text: p })))
        : null);
  }

  // Under a row in the video tag's list: what to record, readable without opening anything.
  const note = (item) => (state.view === VIEW ? memo(item, "video-note") : null);

  // In the detail drawer, wherever the item is opened from.
  function drawerLine(item) {
    const block = memo(item, "video-note");
    return block ? h("div", { class: "controls video-line" },
      h("span", { class: "dim", text: L().memo }), block) : null;
  }

  return { TAG, VIEW, chip, note, drawerLine };
})();
