"""Offline browser checks for the package's own generated pages."""

from __future__ import annotations

from .common import require
from .video import offline_browser
from .web import FOLDERS, MODES, read_data

PROBE = """() => {
 const packet=JSON.parse(document.querySelector('#course-data').textContent);
 const canvas=document.createElement("canvas"); canvas.width=640; canvas.height=360;
 const ctx=canvas.getContext("2d", {willReadFrequently:true});
 let samples=0;
 for(const course of packet.courses)for(const ch of course.chapters){
   for(const [mode,time] of Object.entries(ch.time)){
     for(const [ix,cue] of time.cues.entries()){
       let paths=[];
       for(const frame of [cue.start,cue.land,cue.end-1]){
         const step=FinalsMotion.draw(canvas,ch,mode,frame);
         if(step!==ix)throw Error("Cue index mismatch");
         const pix=ctx.getImageData(0,0,640,360).data;
         let low=255,high=0,hash=0;
         for(let k=0;k<pix.length;k+=28){
           low=Math.min(low,pix[k]);high=Math.max(high,pix[k]);hash=(hash*31+pix[k])|0;
         }
         if(high-low<55)throw Error("Low-contrast frame");
         paths.push(hash);samples++;
       }
       if(new Set(paths).size<2)throw Error("No motion across three samples");
     }
   }
 }
 return samples;
}"""


def exercise(dest, info, browser=None):
    errors = []
    with offline_browser(browser) as ctx:
        page = ctx.new_page()
        page.set_default_timeout(12000)
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.on(
            "request",
            lambda r: (
                errors.append("意外网络请求") if r.url.startswith(("http:", "https:")) else None
            ),
        )
        master = read_data(dest / "随身复习.html")
        chapters = master["courses"][0]["chapters"]
        tested = 0
        for mode in MODES:
            for i, ch in enumerate(chapters, 1):
                p = dest / FOLDERS[mode] / f"{i:02}.html"
                page.goto(p.as_uri())
                require(page.locator("#current").inner_text().endswith(ch["title"]), "单章标题有误")
                require(page.locator("#editions").is_hidden(), "单章不应跳到另一版本")
                if ch["time"][mode].get("track"):
                    page.locator("#play").click()
                    from playwright.sync_api import expect

                    expect(page.locator("#scrub")).not_to_have_value("0", timeout=9000)
                    require(page.locator("#issue").is_hidden(), "浏览器无法播放音频")
                    page.locator("#play").click()
                tested += 1
        page.goto((dest / "index.html").as_uri())
        require(page.locator("#resources a").count() == 2, "文档入口缺失")
        for i, _ in enumerate(chapters, 1):
            page.locator(".entry").nth(i - 1).click()
            for mode in MODES:
                page.locator("#" + mode).click()
                require(
                    page.locator("#movie").is_visible() == (i in info["selected"]), "视频入口异常"
                )
        page.goto((dest / "随身复习.html").as_uri())
        samples = page.evaluate(PROBE)
        dimensions = [(1440, 920), (820, 1080), (390, 860), (320, 710)]
        for width, height in dimensions:
            page.set_viewport_size(dict(width=width, height=height))
            require(
                page.evaluate("document.documentElement.scrollWidth<=innerWidth+1"),
                f"页面横向溢出 {width}",
            )
            require(
                page.evaluate("""() => {
                const controls=document.querySelector('.controls');
                return controls.scrollWidth<=controls.clientWidth+1;
            }"""),
                f"播放控制条溢出 {width}",
            )
        page.locator("#search").fill(chapters[-1]["points"][-1]["title"])
        require(page.locator(".entry").count() > 0, "搜索知识点无结果")
        page.locator(".entry").last.click()
        page.locator("#search").fill("")
        page.locator("#ambient").click()
        page.locator("#outline").click()
        require(page.locator("#body details").count() >= 1, "章节提纲为空")
        page.locator("#test").click()
        page.get_by_role("button", name="核对答案", exact=True).click()
        page.get_by_role("button", name="再练", exact=True).click()
        page.get_by_role("button", name="只看再练 1").click()
        require(page.locator("#quiz .claim").count() == 1, "再练列表异常")
        page.get_by_role("button", name="核对答案", exact=True).click()
        page.get_by_role("button", name="已掌握", exact=True).click()
        require(page.locator("#score").inner_text().startswith("已掌握 1 "), "自测记录异常")
        require(not errors, "离线交互异常 " + " / ".join(errors[:2]))
        return dict(
            standalone=tested,
            framesSampled=samples,
            viewports=[w for w, h in dimensions],
            quiz=True,
        )
