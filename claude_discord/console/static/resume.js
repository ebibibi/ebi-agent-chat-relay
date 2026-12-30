// Why a conversation that is "waiting to resume automatically" will go on without anyone, and
// when, if that is known (item.resume, from resumption.py). Loaded before app.js, whose rows
// call note() while rendering. Server data reaches the page through textContent only.
"use strict";

window.ConsoleResume = (() => {
  const L = {
    en: { wait: "after a job outside finishes", schedule: (at) => `next run ${at}`,
          restart: "after the restart", child: "after a child thread reports" },
    ja: { wait: "外の処理が終わったら", schedule: (at) => `次の実行 ${at}`,
          restart: "再起動のあと", child: "子スレッドの報告のあと" },
  };
  function when(iso) {
    const at = new Date(iso);
    if (!iso || isNaN(at)) return "";
    const lang = document.documentElement.lang;
    const time = at.toLocaleTimeString(lang, { hour: "2-digit", minute: "2-digit", hourCycle: "h23" });
    if (at.toDateString() === new Date().toDateString()) return time;
    return `${at.toLocaleDateString(lang, { month: "numeric", day: "numeric" })} ${time}`;
  }
  // "" unless the row shows that state: a running or marked conversation says something else.
  function note(item) {
    if (item.status !== "auto_resume" || !item.resume) return "";
    const words = L[document.documentElement.lang === "ja" ? "ja" : "en"];
    if (item.resume.by !== "schedule") return words[item.resume.by] || "";
    const at = when(item.resume.at);
    return at ? words.schedule(at) : "";
  }
  return { note };
})();
