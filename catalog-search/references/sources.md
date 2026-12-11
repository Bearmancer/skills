# Sources: what each exposes and what failed

Per-site state only: what each source gives, the route that worked, and walls. Dated measurements, clause baselines, the count spread and the worked example live in `playbook.md`; the method lives in `SKILL.md`. Measured 2026-12-02, 2026-12-09 and 2026-12-12 (marked per row). Re-verify before relying on a field.

## AVBASE (avbase.net) — 2026-12-02, re-checked 2026-12-09

- Best structure: maker page, label, series page (volumes in release order with dates), work page (tags, cast, description).
- Title and blurb search `works?q=<urlencoded>` states its result count; exact phrases work (`最初は抵抗` 9 works, `最初は嫌がる` 1 work). The count spans title + blurb + cast — treat it as discovery breadth, not a cast-confirmed filmography size. Name-scoped keyword baselines: `playbook.md`.
- Work-page tags stop at the setting (`エステ・マッサージ`, `マッサージ・リフレ`): no reluctance, surprise or pacing tags (2026-12-02). The 豊胸 tag 404s.
- Freshest checked source: a 2027-01-08 dated work appeared in results (2026-12-09).
- Work id form: `<maker-prefix>:<CODE>`, for example `peachdp:PTS-499`, `gos:GS-1877`, `faleno:FTK-012`. A bare code also resolves (`NASK-476`).
- Fetching: the 2026-12-02 note said static fetch was enough; on 2026-12-09 a static fetch returned the shell — client-rendered now, extract through a rendering fetcher (tavily advanced worked). Parse result lists by splitting on the id-line anchor first — the failure notes live in `playbook.md`.
- Tag pages `tags/<tag>` (URL-encoded) list works for one tag; the count caps at 10000 (レズ shows 10000+, 334 pages, 2026-12-12). A tag page can carry a text filter: `tags/<tag>?q=<term>`.
- Tags are hierarchical: a parent page lists its 子タグ (child tags). The NTR family is the parent tag 寝取り・寝取られ・NTR (10000+, capped) with child 寝取られ (`tag_id=52070`) — the child carries only 1 work (JGAHO-222, re-verified on a second read 2026-12-12); the NTR mass sits in the parent tag. Bare `tags/寝取られ` and the `tag_id=52070` URL resolve the same page. レズ (`tag_id=47`) holds 10000+ across 334 pages. Read a tag's parent/child row before counting on its mass.
- `works?q=` gotcha: a query with `%20` separators intermittently returns an empty extraction shell even for valid queries; re-run the same query with `+` separators — a true zero renders a full page reading `検索結果 0` (measured 2026-12-12). Session numbers in `playbook.md`.

## JAV performer and filmography sites — 2026-12-09

| Source                            | Gives                                                                                                                                                          | Route that worked                                                                                   | Limit                                                                                                                                                                                                                   |
| --------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Scenedex                          | scene-level DB: works AND scene counts, debut work/date, maker % share, co-stars, tattoos                                                                      | exa fetch renders fully                                                                             | its birthdate row conflicts with other bio sources (see `playbook.md` conflicts); exa fetch renders page 1 (~30 rows) only — pagination untested (2026-12-12)                                                           |
| JAVSimilar                        | filmography with English tag facets, Solo filter                                                                                                               | exa fetch                                                                                           |                                                                                                                                                                                                                         |
| JAVDatabase                       | idol page with codes + titles                                                                                                                                  | tavily advanced                                                                                     | both `/idols/` and `/idiols/` resolve                                                                                                                                                                                   |
| JavCup                            | filmography incl. uncensored; alias list; physical profile                                                                                                     | exa search content                                                                                  | richest alias list of the checked sites                                                                                                                                                                                 |
| JAV Cafe                          | filmography; states release-date range                                                                                                                         | tavily advanced                                                                                     |                                                                                                                                                                                                                         |
| NUKIPICK                          | per-work FANZA official sample player + rating; per-actress 出演作 count                                                                                       | tavily advanced                                                                                     | content id lowercased in path (`ksbj00419`)                                                                                                                                                                             |
| avsagashi                         | works newest-first with 別名義 labels                                                                                                                          | exa search                                                                                          |                                                                                                                                                                                                                         |
| avactress.net                     | actress works list                                                                                                                                             | exa search                                                                                          | URL-level evidence only                                                                                                                                                                                                 |
| JAV CodeWiki                      | profile + filmography                                                                                                                                          | exa search                                                                                          | UNRELIABLE: measurement outlier + severe undercount — pointer only                                                                                                                                                      |
| javhdnow, jav.do, Javhub, JAVTool | filmography counts in search-result titles                                                                                                                     | tavily search                                                                                       | search-hit evidence only; pages not opened                                                                                                                                                                              |
| IAFD — 2026-12-12                 | western + JAV titles: search `ramesearch.asp?searchtype=comprehensive&searchstring=<name>`; person `/person.rme/id=<uuid>`; studio `/studio.rme/studio=<id>/…` | firecrawl_scrape renders all three (tavily advanced + exa web_fetch still wall — see blocked table) | person filmography columns Title / Year / Distributor / Notes; studio columns Title / Label / Year (no dates — dates live on title pages); scene-number AKA ("Exploited College Girls 2224") doubles as cadence anchors |

Blocked or partial — 2026-12-09:

| Source  | Wall                                                                                      | Note                                                                                                                   |
| ------- | ----------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------- |
| IAFD    | tavily advanced + TinyFish 17-char shell; exa web_fetch SOURCE_NOT_AVAILABLE (2026-12-12) | unblocked 2026-12-12 via firecrawl_scrape — dated row in the JAV table above; served a full studio crawl on 2026-12-02 |
| StashDB | same wall (login)                                                                         | keyed GraphQL path per `performer-filter.md` is the intended route                                                     |
| JAVDB   | age gate passes; `f=actor` cards don't render                                             | actor pages need a rendered browser or API                                                                             |
| TMDB    | one performer-name probe returned only an unrelated person (2026-12-09)                   | coverage beyond that single probe untested; do not use                                                                 |

## JAVBus (javbus.com) — 2026-12-12

- Best structure: genre index (`/genre`, zh-TW by default; `/en/genre`, `/ja/genre` language variants), genre pages `/genre/<id>`, works with codes, dates, HD/magnet flags, pagination.
- Route that worked: `firecrawl_interact` (rendered-browser lane, first tool for "click, type, fill a form" per `.agents/references/mcp/routing.md`). Tavily and zenrows `extract`/plain scrape return a JS shell or the gate only. The ZenRows browser lane is a wall on this host: HTTP 402 AUTH012 (subscription).
- Gate before any page: variants seen 2026-12-12 — a 我已經成年 button; a region survey (radios + 送出答案); a driving-rule quiz (answer the legally correct option, then submit). All passable by prompting the interact agent; a re-gate can appear per session, so re-answer it inside the same interact session.
- Genre combination (the tag-intersection tool): multi-select panel 多選類別, checkboxes `name="gr_sel"` with the genre ids as values, submit 提交 → URL joins ids with a dash: measured `/genre/1d-13` (女同性戀 + 成熟的女人), page title 成熟的女人+女同性戀, counts 已有磁力 1058 / 全部影片 2936. Multi-select checkboxes are unlabeled in the ARIA tree — address them by `input[value="<genre id>"]`, not by label.
- No NTR family in the genre index: the full 主題 section contains no NTR/寢取/寝取 genre, and no 阿姨/叔母 (aunt) genre exists anywhere on the index (2026-12-12, full index read). Nearest tag facets: 出軌 (affair) `4r`, 通姦 (adultery) `3g`, 獵豔 (seducing) `1e`, 亂倫 (incest) `20`. Aunt-role works are reachable only through title text (AVBASE `q=`) or performer pages.
- Section sizes on the multi-select panel: 主題 68 · 角色 43 · 服裝 32 · 體型 15 · 行為 27 · 玩法 27 · 類別 64 · 其他 217. IDs captured below; 行為 tail, 玩法 tail, 類別 and 其他 ids were not captured this session.
- Filters `/genre/hd` and `/genre/sub` are quality/subtitle switches, not genres.

Captured genre ids (zh-TW label → `/genre/<id>`, 2026-12-12):

| 主題                       | id |   | 角色           | id |   | 服裝       | id |   | 體型       | id |
| -------------------------- | -- | - | -------------- | -- | - | ---------- | -- | - | ---------- | -- |
| 折磨                       | 62 |   | 黑幫成員       | 5w |   | 女戰士     | 5h |   | 超乳       | 5d |
| 嘔吐                       | 5g |   | 童年朋友       | 5k |   | 及膝襪     | 5c |   | 肌肉       | 4x |
| 觸手                       | 59 |   | 公主           | 5i |   | 娃娃       | 5b |   | 乳房       | 3n |
| 蠻橫嬌羞                   | 57 |   | 亞洲女演員     | 5f |   | 女忍者     | 56 |   | 嬌小的     | 3k |
| 處男                       | 52 |   | 伴侶           | 58 |   | 女裝人妖   | 55 |   | 屁股       | 2k |
| 正太控                     | 4y |   | 講師           | 4s |   | 內衣       | 50 |   | 高         | 2i |
| 出軌                       | 4r |   | 婆婆           | 4l |   | 猥褻穿著   | 4z |   | 變性者     | 2g |
| 瘙癢                       | 4e |   | 格鬥家         | 4h |   | 兔女郎     | 4p |   | 無毛       | 22 |
| 運動                       | 4d |   | 女檢察官       | 3o |   | 貓耳女     | 4n |   | 胖女人     | 1t |
| 女同接吻                   | 4a |   | 明星臉         | 39 |   | 女祭司     | 4k |   | 苗條       | 1f |
| 性感的                     | 49 |   | 女主人、女老板 | 38 |   | 泡泡襪     | 4i |   | 孕婦       | 15 |
| 美容院                     | 44 |   | 模特兒         | 34 |   | 制服       | 3i |   | 成熟的女人 | 13 |
| 處女                       | 41 |   | 秘書           | 32 |   | 緊身衣     | 3a |   | 蘿莉塔     | w  |
| 爛醉如泥的                 | 40 |   | 美少女         | 30 |   | 裸體圍裙   | 2s |   | 貧乳・微乳 | t  |
| 殘忍畫面                   | 3x |   | 新娘、年輕妻子 | 2z |   | 迷你裙警察 | 2m |   | 巨乳       | e  |
| 妄想                       | 3w |   | 姐姐           | 2w |   | 空中小姐   | 2l |   |            |    |
| 惡作劇                     | 3v |   | 格鬥家         | 2q |   | 連褲襪     | 28 |   |            |    |
| 學校作品                   | 3t |   | 車掌小姐       | 2o |   | 身體意識   | 1w |   |            |    |
| 粗暴                       | 3r |   | 寡婦           | 2f |   | OL         | 18 |   |            |    |
| 通姦                       | 3g |   | 千金小姐       | 2b |   | 和服・喪服 | 12 |   |            |    |
| 姐妹                       | 3e |   | 白人           | 2a |   | 體育服     | y  |   |            |    |
| 雙性人                     | 3d |   | 已婚婦女       | 29 |   | 內衣       | v  |   |            |    |
| 跳舞                       | 3c |   | 女醫生         | 27 |   | 水手服     | m  |   |            |    |
| 性奴                       | 3b |   | 各種職業       | 26 |   | 學校泳裝   | l  |   |            |    |
| 倒追                       | 37 |   | 妓女           | 23 |   | 旗袍       | k  |   |            |    |
| 性騷擾                     | 35 |   | 賽車女郎       | 21 |   | 女傭       | j  |   |            |    |
| 其他                       | 2y |   | 女大學生       | 1x |   | 迷你裙     | i  |   |            |    |
| 戀腿癖                     | 2x |   | 展場女孩       | 1v |   | 校服       | a  |   |            |    |
| 偷窥                       | 2v |   | 女教師         | 1n |   | 泳裝       | 9  |   |            |    |
| 花癡                       | 2t |   | 母親           | 1k |   | 眼鏡       | 8  |   |            |    |
| 男同性恋                   | 2r |   | 家教           | 1c |   | 角色扮演   | 1  |   |            |    |
| 情侶                       | 2e |   | 护士           | 17 |   | 哥德蘿莉   | 6b |   |            |    |
| 戀乳癖                     | 2d |   | 蕩婦           | 10 |   |            |    |   |            |    |
| 亂倫                       | 20 |   | 黑人演員       | z  |   |            |    |   |            |    |
| 其他戀物癖                 | 1y |   | 女生           | p  |   |            |    |   |            |    |
| 偶像藝人                   | 1u |   | 女主播         | c  |   |            |    |   |            |    |
| 野外・露出                 | 1i |   | 高中女生       | b  |   |            |    |   |            |    |
| 獵豔                       | 1e |   | 服務生         | 7  |   |            |    |   |            |    |
| 女同性戀                   | 1d |   | 魔法少女       | 5r |   |            |    |   |            |    |
| 企畫                       | 11 |   | 學生（其他）   | 65 |   |            |    |   |            |    |
| 10枚組                     | 6h |   | 動畫人物       | 64 |   |            |    |   |            |    |
| 科幻                       | 61 |   | 遊戲的真人版   | 6c |   |            |    |   |            |    |
| 女優ベスト・総集編         | 6i |   | 超級女英雄     | 6f |   |            |    |   |            |    |
| 温泉                       | 6j |   |                |    |   |            |    |   |            |    |
| M男                        | 6k |   |                |    |   |            |    |   |            |    |
| 原作コラボ                 | 6l |   |                |    |   |            |    |   |            |    |
| 16時間以上作品             | 6n |   |                |    |   |            |    |   |            |    |
| デカチン・巨根             | 6o |   |                |    |   |            |    |   |            |    |
| ファン感謝・訪問           | 6p |   |                |    |   |            |    |   |            |    |
| 動画                       | 6q |   |                |    |   |            |    |   |            |    |
| 巨尻                       | 6r |   |                |    |   |            |    |   |            |    |
| ハーレム                   | 6s |   |                |    |   |            |    |   |            |    |
| 日焼け                     | 6t |   |                |    |   |            |    |   |            |    |
| 早漏                       | 6u |   |                |    |   |            |    |   |            |    |
| キス・接吻                 | 6v |   |                |    |   |            |    |   |            |    |
| 汗だく                     | 6w |   |                |    |   |            |    |   |            |    |
| スマホ専用縦動画           | 77 |   |                |    |   |            |    |   |            |    |
| Vシネマ                    | 7d |   |                |    |   |            |    |   |            |    |
| Don Cipote's choice        | 7c |   |                |    |   |            |    |   |            |    |
| アニメ                     | 7f |   |                |    |   |            |    |   |            |    |
| アクション                 | 7g |   |                |    |   |            |    |   |            |    |
| イメージビデオ（男性）     | 7h |   |                |    |   |            |    |   |            |    |
| 孕ませ                     | 7i |   |                |    |   |            |    |   |            |    |
| ボーイズラブ               | 7j |   |                |    |   |            |    |   |            |    |
| ビッチ                     | 7t |   |                |    |   |            |    |   |            |    |
| 特典あり（AVベースボール） | 7u |   |                |    |   |            |    |   |            |    |
| コミック雑誌               | 7v |   |                |    |   |            |    |   |            |    |
| 時間停止                   | 7w |   |                |    |   |            |    |   |            |    |

行為 (captured head): 顏面騎乘 4w · 食糞 4t · 足交 4j · 母乳 47 · 手指插入 46 · 按摩 45 · 女上位 42 · 舔陰 3q · 拳交 3l · 深喉 3f · 69 2h · 淫語 24 · 潮吹 1z — tail (乳交 through 肛内中出) ids not captured.
玩法 (captured head): 立即口交 51 · 女優按摩棒 4f · 子宮頸 4c · 催眠 4b · 乳液 3z · 羞恥 3y — tail (凌辱, 拘束, 輪姦, 強姦, SM …) ids not captured.
類別 (names only): 合作作品, 恐怖, 給女性觀眾, 教學, DMM專屬. 其他 (names only, 217 items): オナサポ, アスリート, 覆面・マスク, ハイクオリティVR, ヘルス・ソープ …

## Other catalogs — 2026-12-02, carried; rows added 2026-12-12

| Source                               | Use                                                                                                                                                                             | Limit                                                          |
| ------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------- |
| minnano-av                           | maker and series pages with full runs and counts                                                                                                                                | actress-page works list lazy-loads (2026-12-09); no style tags |
| JAV-A                                | series page states "N works", numbered run                                                                                                                                      | search by site only                                            |
| FANZA                                | official store, maker then genre filter; content id `h_021pts` + 5 digits (`PTS-499` is `h_021pts00499`)                                                                        | genre filter keeps esthetic and massage separate; combine both |
| MissAV, JavTrailers                  | English titles, label pages                                                                                                                                                     | no series grouping; verify any hit back on AVBASE by code      |
| javinfo.dev                          | cast, cup filter                                                                                                                                                                | no natural-versus-enhanced flag                                |
| releaseindex.app — 2026-12-12        | studio release-date catalog (per-release dates; cadence checks)                                                                                                                 | exa fetch                                                      | age-gate interstitial (text parses); lazy-load shows ~30–60 rows per fetch; recent window only (~105 indexed for Exploited College Girls) |
| shutsuen.com, avjoyu.jp — 2026-12-12 | FANZA-credit filmography with single/omnibus split and per-year counts (shutsuen: 657 works, 228 solo, 429 omnibus incl. 316 総集編); javtrailers.com = plain newest-first list | exa search content / exa fetch                                 | FANZA-credit only; counts are per-site snapshots — carry site + date, never merge |

## Quality signals for 1970s titles — 2026-12-03, one performer's filmography sampled

| Source                          | Route that worked                                                                                                                                                                                                                                          | Gives                                                                                                                                                                                                             | Limit                                                                                                                                                                                                                                                            |
| ------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| IAFD title page                 | search `GET https://www.iafd.com/ramesearch.asp?searchtype=comprehensive&searchstring=<name>` (path-style search 404s); person `https://www.iafd.com/person.rme/id=<uuid>`; title `.../title.rme/id=<uuid>`; `perfid=<Name>` redirects for some names only | `Magazine Reviews` (Adam Film World, Hustler Erotic Video), `Honors and Awards` (AVN awards, AVN 500 Greatest Adult Films), `External Reviews` (RAME, Adult DVD Talk). Year and minutes by regex on stripped text | no user rating; 1970s coverage sparse; per-signal coverage on a 98-title sample (2026-12-11) in `quality-ranking.md`. Plain fetch returns a JS shell; the TinyFish fetch renders search and title pages                                                          |
| Wikipedia canon and award lists | static GET, 200: `Golden_Age_of_Porn` (names the canon titles), `XRCO_Hall_of_Fame`, `XRCO_Award`                                                                                                                                                          | canon and hall-of-fame lists                                                                                                                                                                                      | `AVN_500_Greatest_Adult_Films` 404s; AVN 500 is readable per title on IAFD only; `XRCO_Hall_of_Fame` lists people, not titles (2026-12-11); the `Adult_Film_Association_of_America` page exists and notes an annual awards ceremony, its title list was not read |

Stub and JS-shell pages do not count as coverage.

## Performer attribute sources — 2026-12-02, Babepedia re-confirmed 2026-12-09

| Source       | Gives                                                                                                                             | Notes                                                                                                                                                                                                                                                                                                                                                     |
| ------------ | --------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| StashDB      | `breast_type`, `cup_size`, `band_size` per performer                                                                              | needs an invite and an API key; see `performer-filter.md`                                                                                                                                                                                                                                                                                                 |
| FreeOnes bio | `Boobs fake` or `natural`, `Bust`, `Cup`, `Bra`, `Butt` as text                                                                   | `https://www.freeones.com/<Slug>/bio`; slug is `First_Last` with every letter after the first lowercased (`A.j._Applegate`); some slugs 404                                                                                                                                                                                                               |
| Babepedia    | `Boobs: Real` / `Natural` / `Fake` (an `Enhanced` label is parsed by `fetch-resumable.mjs` but not yet seen), `Bra/cup size: 34C` | `https://www.babepedia.com/babe/<Slug>`; the bare `/<Slug>` 404s. Slug keeps case (`A.J._Applegate`). A 404 means no page under that slug, not that the performer has no page; `sitemapmain.xml` to `sitemapmain5.xml` list 250,000 `/babe/` URLs for slug lookup. Re-confirmed live 2026-12-09 on one performer (conversions shown, Real/Natural stated) |
| Boobpedia    | performer cup type, aliases, measurements                                                                                         | no scene data                                                                                                                                                                                                                                                                                                                                             |

Measured on 1,573 roster names (2026-12-02): FreeOnes returned a page for nearly all but only 1,273 of the first 1,477 carried a `Boobs` line; Babepedia returned 1,572 rows with 1,473 carrying one. A value can be a bare cup (`B`, `DD`) rather than band plus cup, so compare cup letters only. Re-run 2026-12-10 on the 1,572-name GF roster: FreeOnes 404 on nearly every name through `fetch-resumable.mjs` (slug form unchanged) — route regressed, re-check before depending; Babepedia 1,572/1,572 ok, 1,473 parsed.

## Rate limits — 2026-12-02

- FreeOnes: 96 of 1,573 failed with 429 at concurrency 4, 100 ms delay.
- Babepedia: 119 of 1,573 failed at concurrency 2, 300 ms; a retry at the same rate fetched 0 of 119. Concurrency 1, 1.5 s delay and a shared backoff did the 1,098 remaining rows with 0 failures.
- A plain GET of an unrelated site's page can return an analytics script as the first text; slice around the field names instead of reading the head.

Shell and Bun path pitfalls live in `shell-gotchas`.
