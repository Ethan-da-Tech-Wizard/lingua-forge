use lingua_forge::chat::{self, ChatEvent, ChatHandle};
use lingua_forge::dictionary::DictionaryEngine;
use lingua_forge::grammar;
use lingua_forge::packs::PackRegistry;
use lingua_forge::translate::translate;
use lingua_forge::transliterator::latin_to_devanagari;
use slint::{ComponentHandle, SharedString, Weak};
use std::path::PathBuf;
use std::rc::Rc;
use std::sync::{Arc, Mutex};

slint::include_modules!();

const LANGS: [&str; 3] = ["en", "hi", "hi-Latn"];

fn packs_dir() -> PathBuf {
    if let Ok(p) = std::env::var("LINGUA_PACKS") {
        return p.into();
    }
    let local = PathBuf::from("packs");
    if local.exists() {
        return local;
    }
    PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("packs")
}

fn course_text(reg: &PackRegistry) -> String {
    let Some(c) = reg.courses.get("en_to_hi") else {
        return "Course pack not found.".into();
    };
    let mut s = format!("{}\n{}\n\n", c.audience_label, c.subtitle);
    for m in &c.modules {
        s += &format!("━━ {}  [{}]\n{}\n\n", m.title, m.time_range, m.goal);
        for sec in &m.sections {
            s += &format!("▸ {}\n{}\n", sec.heading, sec.body);
            for row in &sec.table {
                s += &format!("    {}\n", row.join("   │   "));
            }
            s += "\n";
        }
        for d in &m.drills {
            s += &format!("✎ {}  →  {}   (type: {})\n", d.prompt, d.expected_deva, d.hint_latin);
        }
        s += "\n";
    }
    s
}

fn laws_text(reg: &PackRegistry, target: &str, ui: &str) -> String {
    reg.list_laws(target, ui)
        .iter()
        .map(|l| format!("■ {}  ({})\n  {}\n  {}\n  e.g. {}\n", l.title, l.id, l.pattern, l.explanation, l.example_line))
        .collect::<Vec<_>>()
        .join("\n")
}

fn main() {
    let reg = Rc::new(PackRegistry::load(&packs_dir()));
    let dict = Arc::new(DictionaryEngine::new(&packs_dir()));
    let ui_lang = Rc::new(std::cell::RefCell::new("en".to_string()));
    let room: Arc<Mutex<Option<ChatHandle>>> = Default::default();
    let host_slot: Arc<Mutex<Option<Arc<Mutex<Option<ChatHandle>>>>>> = Default::default();

    let app = App::new().unwrap();
    app.set_course_text(course_text(&reg).into());
    app.set_laws_text(laws_text(&reg, "hi", "en").into());
    app.set_dict_count(format!("{} dictionary entries, fully offline", dict.entry_count("hi")).into());

    app.on_ime(|_| {});
    {
        let w = app.as_weak();
        app.on_ime(move |t| {
            if let Some(a) = w.upgrade() {
                a.set_ime_out(if t.is_empty() { "नमस्ते".into() } else { latin_to_devanagari(&t).into() });
            }
        });
    }
    {
        let (w, d) = (app.as_weak(), dict.clone());
        app.on_do_translate(move |t, f, to| {
            let r = translate(&d, &t, LANGS[f as usize], LANGS[to as usize]);
            let mut s = format!("{}\n[{}]", r.text, r.engine);
            if !r.phonetic.is_empty() && r.phonetic != r.text {
                s = format!("{}\n{}\n[{}]", r.text, r.phonetic, r.engine);
            }
            w.upgrade().unwrap().set_tx_result(s.into());
        });
    }
    {
        let (w, d) = (app.as_weak(), dict.clone());
        app.on_do_search(move |q| {
            let res = d.search(&q, "hi", 20);
            let s = if res.is_empty() {
                format!("Nothing found for \"{}\".", q)
            } else {
                res.iter()
                    .map(|e| format!("{}  ({})  {}  [{}]\n   {}\n   {}", e.lemma, e.transliteration, e.ipa, e.pos, e.glosses, e.morph_summary))
                    .collect::<Vec<_>>()
                    .join("\n\n")
            };
            w.upgrade().unwrap().set_dict_result(s.into());
        });
    }
    {
        let (w, r, u) = (app.as_weak(), reg.clone(), ui_lang.clone());
        app.on_do_check(move |t, l| {
            let lang = if l == 1 { "en" } else { "hi" };
            let v = grammar::validate_sentence(&r, &t, lang, &u.borrow());
            let mut s = format!(
                "{}\nChecked: {} {}\nCorrect form: {} {}\n",
                if v.valid { "✔ VALID" } else { "✘ ISSUES FOUND" },
                v.normalized_input,
                v.transliteration,
                v.suggested_fix,
                v.suggested_fix_transliteration
            );
            for d in &v.diagnostics {
                s += &format!("\n• {} [{}]\n  {}\n  Fix: {}\n", d.law_title, d.law_id, d.issue, d.fix_hint);
            }
            w.upgrade().unwrap().set_check_result(s.into());
        });
    }
    {
        let (w, r, u) = (app.as_weak(), reg.clone(), ui_lang.clone());
        app.on_laws_lang_changed(move |i| {
            let t = if i == 1 { "en" } else { "hi" };
            w.upgrade().unwrap().set_laws_text(laws_text(&r, t, &u.borrow()).into());
        });
    }
    {
        let (w, r, u) = (app.as_weak(), reg.clone(), ui_lang.clone());
        app.on_ui_lang_changed(move |i| {
            *u.borrow_mut() = LANGS[i as usize].to_string();
            w.upgrade().unwrap().set_laws_text(laws_text(&r, "hi", &u.borrow()).into());
        });
    }
    {
        let (w, r, u) = (app.as_weak(), reg.clone(), ui_lang.clone());
        app.on_do_build(move |subj, verb, obj, tense, gender, neg, q| {
            let t = ["present_habitual", "present_continuous", "future"][tense as usize];
            let g = if gender == 1 { "f" } else { "m" };
            let b = grammar::build_sentence(&r, "hi", &subj, &obj, &verb, t, g, neg, q, &u.borrow());
            w.upgrade().unwrap().set_build_result(
                format!("{}\n{}\n\n{}\n\nLaws applied: {}", b.sentence, b.transliteration, b.slots_summary, b.laws_summary).into(),
            );
        });
    }
    {
        let (w, d) = (app.as_weak(), dict.clone());
        app.on_local_send(move |text, who, pair| {
            if text.trim().is_empty() {
                return;
            }
            let (la, lb) = (LANGS[(pair / 10) as usize], LANGS[(pair % 10) as usize]);
            let (src, dst) = if who == 0 { (la, lb) } else { (lb, la) };
            let r = translate(&d, &text, src, dst);
            let a = w.upgrade().unwrap();
            let line = format!("{}: {}\n   → {}  {}\n", if who == 0 { "A" } else { "B" }, text, r.text, r.phonetic);
            a.set_local_log(format!("{}{}", a.get_local_log(), line).into());
        });
    }
    {
        let (w, d, hs) = (app.as_weak(), dict.clone(), host_slot.clone());
        app.on_host_room(move |name, li| {
            let lang = LANGS[li as usize].to_string();
            let (w2, d2, l2) = (w.clone(), d.clone(), lang.clone());
            match chat::host(name.to_string(), lang, move |e| push_event(&w2, &d2, &l2, e)) {
                Ok((key, addr, slot)) => {
                    *hs.lock().unwrap() = Some(slot);
                    w.upgrade().unwrap().set_room_info(format!("Give your partner:  {}   key {}", addr, key).into());
                }
                Err(e) => w.upgrade().unwrap().set_room_info(format!("Could not host: {e}").into()),
            }
        });
    }
    {
        let (w, d, rm) = (app.as_weak(), dict.clone(), room.clone());
        app.on_join_room(move |addr, key, name, li| {
            let lang = LANGS[li as usize].to_string();
            let (w2, d2, l2) = (w.clone(), d.clone(), lang.clone());
            match chat::join(&addr, &key, name.to_string(), lang, move |e| push_event(&w2, &d2, &l2, e)) {
                Ok(h) => {
                    *rm.lock().unwrap() = Some(h);
                    w.upgrade().unwrap().set_room_info("Joined. The key is now burned.".into());
                }
                Err(e) => w.upgrade().unwrap().set_room_info(e.into()),
            }
        });
    }
    {
        let (w, rm, hs) = (app.as_weak(), room.clone(), host_slot.clone());
        app.on_room_send(move |t| {
            if t.trim().is_empty() {
                return;
            }
            let sent = if let Some(h) = rm.lock().unwrap().as_ref() {
                h.send(&t);
                true
            } else if let Some(slot) = hs.lock().unwrap().as_ref() {
                if let Some(h) = slot.lock().unwrap().as_ref() {
                    h.send(&t);
                    true
                } else {
                    false
                }
            } else {
                false
            };
            let a = w.upgrade().unwrap();
            let line = if sent { format!("me: {}\n", t) } else { "(nobody has joined yet)\n".to_string() };
            a.set_room_log(format!("{}{}", a.get_room_log(), line).into());
        });
    }

    app.run().unwrap();
}

fn push_event(w: &Weak<App>, d: &Arc<DictionaryEngine>, my_lang: &str, e: ChatEvent) {
    let (w, d, my) = (w.clone(), d.clone(), my_lang.to_string());
    let _ = slint::invoke_from_event_loop(move || {
        let Some(a) = w.upgrade() else { return };
        let line = match e {
            ChatEvent::Status(s) => format!("• {}\n", s),
            ChatEvent::Message { from, lang, text } => {
                let t = translate(&d, &text, &lang, &my);
                format!("{}: {}\n   ({})\n", from, t.text, text)
            }
        };
        a.set_room_log(SharedString::from(format!("{}{}", a.get_room_log(), line)));
    });
}
