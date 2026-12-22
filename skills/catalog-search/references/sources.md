# Sources: URL forms, routes and traps

What a site answered before is a lead: sites move, so open one page before you rely on a form, and rewrite the entry in place when it has changed. A route here is a tool of the servers that `web-mcp-routing` covers.

## Facets: where each one is a tag

| Facet                 | JAVBus genre                                                                          | AVBASE tag                                                | As text                                    |
| --------------------- | ------------------------------------------------------------------------------------- | --------------------------------------------------------- | ------------------------------------------ |
| Lesbian               | `1d` レズ, `4a` レズキス                                                              | レズ                                                      |                                            |
| Mature woman          | `13` 熟女; by decade `hz`, `i7`, `i3`, `ie`                                           | 熟女                                                      |                                            |
| Glasses               | `8` めがね, `hv` メガネ                                                               | メガネ; 眼鏡 is no tag                                    | メガネ, 眼鏡                               |
| Married woman         | `29` 人妻                                                                             | not checked                                               | 人妻                                       |
| NTR, either direction | `4r` 寝取り・寝取られ, `is`; affair `3g` 不倫                                         | 寝取り・寝取られ・NTR; its child 寝取られ is nearly empty |                                            |
| Reverse NTR           | none: read the direction off the title                                                | none                                                      | 逆NTR, 逆寝取り, 逆寝取られ                |
| Reversed roles        | `63` and `ev` 逆レイプ, `37` 逆ナン, `fx` 逆ナンパ                                    | not checked                                               |                                            |
| Seduction             | `1e` ナンパ, `g0` 誘惑                                                                | not checked                                               |                                            |
| Aunt                  | `es` 叔母さん                                                                         | none                                                      | 叔母, おばさん                             |
| Stepmother, mother    | `4l` 義母; `1k` お母さん, `hk` 母親                                                   | not checked                                               | 義母                                       |
| Incest, adults        | `20` 近親相姦, `ji`                                                                   | not checked                                               |                                            |
| Enhanced              | none in the registry                                                                  | none: 豊胸 is no tag                                      | go by the performer: `performer-filter.md` |
| Massage salon         | `44` エステ, `ia` エステ・マッサージ, `45`                                            | エステ・マッサージ, マッサージ・リフレ                    | エステ                                     |
| Blindfold, hypnosis   | `ic` 目隠し, `4b` 催眠・洗脳                                                          | not checked                                               | rarely in titles                           |
| Reluctance, surprise  | none                                                                                  | none: tags stop at the setting                            | phrases such as 最初は抵抗                 |
| Negatives             | compilation `2`, `6i`, `h2`, `jh`; long runtime `43`, `6n`; VR `7x`, `i8`, `e0`, `jb` | not checked                                               | 総集編, ベスト                             |

For any other facet, grep [javbus-genres.tsv](javbus-genres.tsv) by label. It has the columns id, section, Japanese label and Traditional Chinese label. The site shows it only behind its gate, so this copy saves a session.

## AVBASE (avbase.net)

The best structure of the Japanese catalogs: maker, label and series pages in release order with dates, work pages with tags, cast and blurb, and announced works months ahead.

- **Forms:** `/works?q=<text>`, `/tags/<tag>`, `/tags/<tag>?q=<text>` for text within a tag, `/talents/<name>`, `/makers/<name>`, `/labels/<name>`, `/series/<name>`, `/works/<id>`. The id is the code, sometimes behind a maker prefix (`peachdp:PTS-499`), and the bare code resolves too.
- **Route:** client-rendered, so use a route that renders: `tavily/extract` with advanced depth, or `firecrawl/scrape`.
- **`q=` spans title, blurb and cast,** and matches exact phrases. Its count is breadth of discovery, never a filmography. A name plus a term, `q=<name> <term>`, tests vocabulary.
- **Zero or shell:** a true zero is a full page with `検索結果0`, with or without a space before the figure. An empty extraction of a search is a failed fetch, which `%20` between the words sometimes causes: run it again with `+`. An empty extraction of a `/tags/` page mostly means a 404, so there is no such tag: `firecrawl/scrape` and `zenrows/scrape` report the status, which settles it.
- **Tags form a tree.** A child can be nearly empty while the works sit in the parent, so read the tag's 子タグ row and the parent's count before you trust a count. Counts stop at 10000+.
- **Splitting a rendered list:** cut it into entries before you read any field, because a lazy pattern over the whole page pairs one work's maker with another's title. Each entry has one `/works/date/` link, with the id just above it. The number of those links is the number of rows you must get.
- **Talent page:** birthdate, home prefecture, height, measurements, agency history, credited works, X account.

## JAVBus (javbus.com)

The site for tag intersection: `/genre/<id>-<id>`, with any number of ids, lists the works that have all of them. Two ids whose labels name the same facet, such as `8` and `hv`, are therefore alternatives: open one address for each combination and join the lists by code. Pages give codes, dates and two totals, works with a download link and all works.

- **Route:** `firecrawl/interact`, keeping the `scrapeId` of the first answer, because the session is lost without it. Readers and plain scrapes get the gate or an empty shell, and the Bright Data browser refuses the site.
- **Gate:** an adult confirmation (checkbox 我已經成年, button 確認), then sometimes a region question or a short driving-law quiz with 送出答案. It can come back within a session, so answer it in the session that reads the page. After it, a combination URL opens directly.
- **Read labels in Japanese** (`/ja/genre`). The default Chinese labels are loose translations that hide genres: 寝取り・寝取られ shows as 出軌, 義母 as 婆婆.
- **Picking by hand:** button 多選類別, checkboxes `input[value="<id>"]` with no accessible name, submit 提交.
- **`hd` means two things:** the HD filter and the genre 縛り in その他. `/genre/hd` and `/genre/sub` are the HD and subtitle filters.

## Other Japanese catalogs

| Source                                           | Gives                                                                                                         | Route and form                                                                        | Trap                                                                                                     |
| ------------------------------------------------ | ------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------- |
| Scenedex (scenedex.org)                          | Works and scenes, debut, maker share, co-stars, tattoos                                                       | `exa/web_fetch_exa`; `/en/performer/<first-last>`                                     | Only the first 30 or so rows arrive; its birthdates conflict with others                                 |
| JAVSimilar                                       | Filmography with English tags and a solo filter                                                               | `exa/web_fetch_exa`                                                                   |                                                                                                          |
| JAVDatabase                                      | Codes and titles per performer                                                                                | `/idols/<first-last>/`; `tavily/extract` advanced, `firecrawl/scrape`                 |                                                                                                          |
| JavCup                                           | The longest alias lists; filmography with uncensored works                                                    | Exa search content                                                                    |                                                                                                          |
| JAV Cafe                                         | Filmography and the range of release dates                                                                    | `tavily/extract` advanced                                                             |                                                                                                          |
| NUKIPICK                                         | One work's official sample and rating, works per performer                                                    | `tavily/extract` advanced; content id in lower case (`ksbj00419`)                     |                                                                                                          |
| AVJOYU (avjoyu.jp), shutsuen.com                 | Solo and compilation counts apart, per year, per genre, makers. shutsuen also finds the cast of a compilation | AVJOYU `/search/?q=<name>`, `/actress/<id>/`; `exa/web_fetch_exa`, `firecrawl/scrape` | Only works sold on FANZA or MGS; no birthdate                                                            |
| techno-db.com                                    | Aliases, birthdate, measurements, works with co-stars                                                         | Exa search content; `/actress/<uuid>`                                                 | Seen only as a search hit                                                                                |
| AVDBS (avdbs.com, Korean)                        | Aliases, birthdate, cup, debut                                                                                | Exa search content; `/menu/actor.php?actor_idx=<n>`                                   | Its birthdate has conflicted with two others                                                             |
| avsagashi                                        | Works newest first, with the other name (別名義) on each                                                      | Exa search                                                                            |                                                                                                          |
| minnano-av                                       | Maker and series pages with full runs                                                                         | Any reader                                                                            | A performer's work list loads late; no style tags                                                        |
| JAV-A                                            | A series page with its number of works                                                                        | Web search limited to the site                                                        |                                                                                                          |
| FANZA                                            | The official store: maker, then genre                                                                         | Content id: maker prefix, then the number in 5 digits (`PTS-499` is `h_021pts00499`)  | Esthetic and massage are separate genres: use both                                                       |
| MissAV, JavTrailers                              | English titles, label pages, newest first                                                                     | Any reader                                                                            | No series; check each hit on AVBASE by code                                                              |
| javinfo.dev                                      | Cast, cup filter                                                                                              | Any reader                                                                            | Does not say natural or enhanced                                                                         |
| avactress.net, javhdnow, jav.do, Javhub, JAVTool | A works list, or a filmography count in the page title                                                        | Web search                                                                            | A lead: open the page before you use it                                                                  |
| JAV CodeWiki, av-lib                             | Profile                                                                                                       | Exa search; `av-lib.com/actress/<slug>/`                                              | Unreliable: CodeWiki's measurements and counts are far off, and av-lib contradicts itself on a birthdate |
| JAVDB                                            | Works                                                                                                         | A rendered browser                                                                    | Performer cards do not load in a scrape                                                                  |

Exa's search content comes from a cache and can be more than a year old. Open the live page before you quote a count from it.

## Western catalogs

- **IAFD.** Search `https://www.iafd.com/results.asp?searchtype=comprehensive&searchstring=<words joined by +>`, person `/person.rme/id=<uuid>`, title `/title.rme/id=<uuid>`, studio `/studio.rme/studio=<id>/<name>.htm`. A guessed `perfid=<Name>` link resolves for some names only, so search. Use `firecrawl/scrape`: Tavily and Exa get a shell. A person's rows have title, year, distributor and notes; a studio's have title, label and year, and full dates are on the title pages. A title page has cast, scene breakdowns, compilation yes or no, magazine and external reviews, honors. A credit name with a scene number in it helps to date a studio's releases.
- **releaseindex.app.** Release dates by studio (`/studio/<name>`), by performer (`/performer/<name>`) and by day: the check for the last six months. Use `exa/web_fetch_exa` or `firecrawl/scrape`. An age notice can stand above the list: read on past it. The index does not reach far back, and a list loads in parts.
- **StashDB.** Scenes and body facts, only with a key: `performer-filter.md` has the query.
- **TMDB:** leave it out. It answered a performer's name with someone else.

## Body facts

- **FreeOnes and Babepedia:** `scripts/fetch-resumable.mjs` reads both, for one name as well as for a roster, and its `SITES` holds the URL form, the fields and what an unknown name looks like. An unknown name means no page under that spelling, not that the performer has none: try the aliases, and for Babepedia look in `sitemapmain.xml` and its numbered siblings.
- **Boobpedia:** `https://www.boobpedia.com/boobs/<First_Last>`. Aliases, measurements, a cup marked `metric` when it is not US sizing, and a career text. No scenes.
