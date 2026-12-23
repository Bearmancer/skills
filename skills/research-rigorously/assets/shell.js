/* shell.js — renders the A-bar (topic picker, chapter picker, font menu, size menu, theme toggle)
   and wires it. Persists font, size and theme in localStorage; every storage access is try/catch
   wrapped since file:// and locked-down browsers can throw. */
(function() {
	var FONTS = [
		["Literata", "Literata:opsz,wght@7..72,400;7..72,600"],
		["Source Serif 4", "Source+Serif+4:opsz,wght@8..60,400;8..60,600"],
		["Newsreader", "Newsreader:opsz,wght@6..72,400;6..72,600"],
		["Crimson Pro", "Crimson+Pro:wght@400;600"],
		["EB Garamond", "EB+Garamond:wght@400;600"],
		["Merriweather", "Merriweather:wght@400;700"],
		["Lora", "Lora:wght@400;600"],
		["Libre Baskerville", "Libre+Baskerville:wght@400;700"],
		["Atkinson Hyperlegible", "Atkinson+Hyperlegible:wght@400;700"],
		["Inter", "Inter:wght@400;600"],
		["IBM Plex Sans", "IBM+Plex+Sans:wght@400;600"],
		["Charter", null],
	];
	var SIZES = ["S", "M", "L", "XL"];
	var THEMES = ["auto", "light", "dark"];
	var root = document.documentElement;
	var store = {
		get: function(k) {
			try {
				return localStorage.getItem(k);
			} catch (e) {
				return null;
			}
		},
		set: function(k, v) {
			try {
				localStorage.setItem(k, v);
			} catch (e) {}
		},
	};

	function find(list, test) {
		return list.filter(test)[0];
	}

	// shell.js lives in assets/, so its parent folder is the site root on any page.
	var SITE = new URL("../", document.currentScript.src).href;
	var topics = window.COURSE_INDEX || [];
	var path = decodeURIComponent(location.pathname);
	var base = decodeURIComponent(new URL(SITE).pathname);
	if (path.indexOf(base) === 0) path = path.slice(base.length);
	var parts = path.split("/").filter(Boolean);
	var answerPage = parts.length === 2 && parts[0] === "answers" && parts[1].endsWith(".html");
	var answerId = answerPage ? parts[1].slice(0, -5) : "";
	var current = answerPage ? null : find(topics, function(t) {
		return t.id === parts[0];
	});
	var courseIndex = Boolean(current) && !(parts.length === 3 && parts[1] === "lessons");
	var lesson = current && !courseIndex;
	var lessonMatch = lesson && parts[2] ? parts[2].match(/^\d+-(ch\d+)-/) : null;
	if (!lessonMatch && lesson && parts[2]) {
		// Teach lessons are 0007-slug.html; their chapter id comes from the number.
		var teachNum = parts[2].match(/^(\d{4})-/);
		if (teachNum) lessonMatch = [teachNum[0], "ch" + parseInt(teachNum[1], 10)];
	}

	function fontOptions() {
		return FONTS.map(function(f) {
			return "<option" + (f[0] === "Charter" ? " selected" : "") + ">" + f[0] + "</option>";
		}).join("");
	}

	function sizeOptions() {
		return SIZES.map(function(s) {
			return "<option" + (s === "M" ? " selected" : "") + ">" + s + "</option>";
		}).join("");
	}

	function barMarkup() {
		var topicCurrent = answerPage ? answerId : (current ? current.id : "");
		var topic = "<select aria-label=\"Topic\" data-topic"
			+ (topicCurrent ? " data-current=\"" + topicCurrent + "\"" : "")
			+ (topicCurrent && !courseIndex ? "" : " data-placeholder=\"Select a topic\"") + "></select>";
		var topicGroup = "<label class=\"grp\"><span class=\"lbl\">Topic</span>" + topic + "</label>";
		var chapter;
		if (lesson) {
			var chapterId = lessonMatch ? lessonMatch[1] : "__unlisted";
			chapter = "<select aria-label=\"Chapter\" data-index data-current=\"" + chapterId + "\"></select>";
		} else if (!answerPage) {
			chapter = "<label class=\"grp\"><span class=\"lbl\">Chapter</span><select aria-label=\"Chapter\" data-index"
				+ " data-placeholder=\"Select a chapter\"" + (current ? "" : " data-follows-topic")
				+ "></select></label>";
		} else {
			chapter = "";
		}
		return "<div class=\"row\">" + topicGroup + chapter
			+ "<span class=\"sep\" aria-hidden=\"true\"></span><div class=\"type-panel\">"
			+ "<span class=\"aa\" aria-hidden=\"true\">Aa</span>"
			+ "<select aria-label=\"Font\" data-font-select>" + fontOptions() + "</select>"
			+ "<select aria-label=\"Size\" data-size-select>" + sizeOptions() + "</select>"
			+ "<button type=\"button\" data-theme-toggle aria-label=\"Colour theme: auto. Activate to change.\" aria-pressed=\"false\">"
			+ "Theme: auto</button></div></div>";
	}

	var bar = document.querySelector(".A-bar");
	if (bar) bar.innerHTML = barMarkup();

	function setTheme(t) {
		if (THEMES.indexOf(t) < 0) t = "auto";
		if (t === "auto") root.removeAttribute("data-theme");
		else root.setAttribute("data-theme", t);
		store.set("theme", t);
		document.querySelectorAll("[data-theme-toggle]").forEach(function(b) {
			b.textContent = "Theme: " + t;
			b.setAttribute("aria-label", "Colour theme: " + t + ". Activate to change.");
			b.setAttribute("aria-pressed", t === "auto" ? "false" : "true");
		});
	}

	document.querySelectorAll("[data-theme-toggle]").forEach(function(b) {
		b.onclick = function() {
			var cur = store.get("theme") || "auto";
			setTheme(THEMES[(THEMES.indexOf(cur) + 1) % THEMES.length]);
		};
	});
	setTheme(store.get("theme") || "auto");

	function loadFont(name) {
		var f = null;
		for (var i = 0; i < FONTS.length; i++) {
			if (FONTS[i][0] === name) {
				f = FONTS[i];
				break;
			}
		}
		if (f && f[1] && !document.querySelector("link[data-font=\"" + name + "\"]")) {
			var l = document.createElement("link");
			l.rel = "stylesheet";
			l.dataset.font = name;
			l.href = "https://fonts.googleapis.com/css2?family=" + f[1] + "&display=swap";
			document.head.appendChild(l);
		}
		root.style.setProperty("--font-body", "\"" + name + "\", Charter, Georgia, serif");
		store.set("font", name);
	}

	function setSize(s) {
		root.dataset.size = s;
		store.set("size", s);
	}

	document.querySelectorAll("[data-font-select]").forEach(function(s) {
		s.onchange = function(e) {
			loadFont(e.target.value);
		};
	});
	document.querySelectorAll("[data-size-select]").forEach(function(s) {
		s.onchange = function(e) {
			setSize(e.target.value);
		};
	});

	var savedFont = store.get("font");
	if (savedFont) {
		loadFont(savedFont);
		document.querySelectorAll("[data-font-select]").forEach(function(s) {
			s.value = savedFont;
		});
	}
	var savedSize = store.get("size");
	if (savedSize) {
		setSize(savedSize);
		document.querySelectorAll("[data-size-select]").forEach(function(s) {
			s.value = savedSize;
		});
	}

	function fill(sel, entries) {
		while (sel.firstChild) sel.removeChild(sel.firstChild);
		var frag = document.createDocumentFragment();
		if (sel.dataset.placeholder) {
			var p = document.createElement("option");
			p.value = "";
			p.textContent = sel.dataset.placeholder;
			frag.appendChild(p);
		}
		entries.forEach(function(c) {
			var o = document.createElement("option");
			o.value = SITE + c.href;
			o.textContent = c.label;
			if (c.id === sel.dataset.current) o.selected = true;
			frag.appendChild(o);
		});
		sel.appendChild(frag);
		// A page missing from its own list still shows itself, so the select always names where you are.
		if (
			sel.dataset.current && !sel.dataset.placeholder && !find(entries, function(c) {
				return c.id === sel.dataset.current;
			})
		) {
			var here = document.createElement("option");
			here.value = "";
			here.textContent = document.title;
			here.selected = true;
			sel.insertBefore(here, sel.firstChild);
		}
		sel.onchange = function(e) {
			if (e.target.value) location.href = e.target.value;
		};
	}

	document.querySelectorAll("[data-index]").forEach(function(sel) {
		if (sel.hasAttribute("data-follows-topic")) {
			fill(sel, []);
			sel.parentNode.hidden = true;
			return;
		}
		fill(sel, (current && current.chapters) || []);
	});

	document.querySelectorAll("[data-topic]").forEach(function(sel) {
		fill(sel, topics);
		var follower = sel.closest(".A-bar").querySelector("[data-follows-topic]");
		if (!follower) return;
		sel.onchange = function(e) {
			var entry = find(topics, function(t) {
				return SITE + t.href === e.target.value;
			});
			var list = (entry && entry.chapters) || [];
			follower.parentNode.hidden = list.length < 2;
			if (list.length < 2) {
				if (entry) location.href = e.target.value;
				return;
			}
			fill(follower, list);
		};
	});
})();
