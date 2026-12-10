//! LAN bilingual chat with a genuinely single-use join key.
//! Host listens on a random port; the first guest that presents the correct key is
//! accepted, then the listener is dropped (key burned, port closed). RAM only.
//! NOTE: traffic is plain TCP on your local network (not yet encrypted).

use rand::Rng;
use serde::{Deserialize, Serialize};
use std::io::{BufRead, BufReader, Write};
use std::net::{TcpListener, TcpStream, UdpSocket};
use std::sync::mpsc::{channel, Sender};
use std::thread;

#[derive(Debug, Clone)]
pub enum ChatEvent {
    Status(String),
    Message { from: String, lang: String, text: String },
}

#[derive(Serialize, Deserialize)]
struct Hello {
    key: String,
    name: String,
    lang: String,
}

#[derive(Serialize, Deserialize)]
struct Reply {
    ok: bool,
    name: String,
    lang: String,
}

#[derive(Serialize, Deserialize)]
struct Wire {
    text: String,
    lang: String,
}

pub struct ChatHandle {
    tx: Sender<String>,
    pub lang: String,
}

impl ChatHandle {
    pub fn send(&self, text: &str) {
        let w = Wire { text: text.to_string(), lang: self.lang.clone() };
        let _ = self.tx.send(serde_json::to_string(&w).unwrap_or_default());
    }
}

pub fn make_key() -> String {
    let alphabet = b"ABCDEFGHJKLMNPQRSTUVWXYZ23456789";
    let mut rng = rand::thread_rng();
    let g = |rng: &mut rand::rngs::ThreadRng| -> String {
        (0..4).map(|_| alphabet[rng.gen_range(0..alphabet.len())] as char).collect()
    };
    format!("LF-{}-{}-{}", g(&mut rng), g(&mut rng), g(&mut rng))
}

fn local_ip() -> String {
    UdpSocket::bind("0.0.0.0:0")
        .and_then(|s| s.connect("10.255.255.255:1").map(|_| s))
        .and_then(|s| s.local_addr())
        .map(|a| a.ip().to_string())
        .unwrap_or_else(|_| "127.0.0.1".into())
}

fn pump(stream: TcpStream, peer: String, on: impl Fn(ChatEvent) + Send + 'static) -> ChatHandle2 {
    let (tx, rx) = channel::<String>();
    let mut w = stream.try_clone().expect("clone stream");
    thread::spawn(move || {
        for line in rx {
            if writeln!(w, "{}", line).is_err() {
                break;
            }
        }
    });
    thread::spawn(move || {
        for line in BufReader::new(stream).lines().map_while(Result::ok) {
            if let Ok(m) = serde_json::from_str::<Wire>(&line) {
                on(ChatEvent::Message { from: peer.clone(), lang: m.lang, text: m.text });
            }
        }
        on(ChatEvent::Status("Partner disconnected. Room wiped from memory.".into()));
    });
    ChatHandle2 { tx }
}

struct ChatHandle2 {
    tx: Sender<String>,
}

/// Returns (key, "ip:port", handle). Handle becomes usable once a guest joins.
pub fn host(
    name: String,
    lang: String,
    on: impl Fn(ChatEvent) + Send + Sync + 'static,
) -> std::io::Result<(String, String, std::sync::Arc<std::sync::Mutex<Option<ChatHandle>>>)> {
    let listener = TcpListener::bind("0.0.0.0:0")?;
    let addr = format!("{}:{}", local_ip(), listener.local_addr()?.port());
    let key = make_key();
    let slot: std::sync::Arc<std::sync::Mutex<Option<ChatHandle>>> = Default::default();
    let (slot2, key2, on) = (slot.clone(), key.clone(), std::sync::Arc::new(on));

    thread::spawn(move || {
        for conn in listener.incoming().flatten() {
            let mut reader = BufReader::new(conn.try_clone().unwrap());
            let mut line = String::new();
            if reader.read_line(&mut line).is_err() {
                continue;
            }
            let Ok(h) = serde_json::from_str::<Hello>(&line) else { continue };
            let mut c = conn;
            if h.key.trim().to_uppercase() != key2 {
                let _ = writeln!(c, "{}", serde_json::to_string(&Reply { ok: false, name: String::new(), lang: String::new() }).unwrap());
                continue;
            }
            let _ = writeln!(c, "{}", serde_json::to_string(&Reply { ok: true, name: name.clone(), lang: lang.clone() }).unwrap());
            let on2 = on.clone();
            let h2 = pump(c, h.name.clone(), move |e| on2(e));
            *slot2.lock().unwrap() = Some(ChatHandle { tx: h2.tx, lang: lang.clone() });
            on(ChatEvent::Status(format!("{} joined. Key burned, no one else can join.", h.name)));
            break; // listener dropped: key is single-use
        }
    });
    Ok((key, addr, slot))
}

pub fn join(
    addr: &str,
    key: &str,
    name: String,
    lang: String,
    on: impl Fn(ChatEvent) + Send + 'static,
) -> Result<ChatHandle, String> {
    let mut s = TcpStream::connect(addr).map_err(|e| format!("Could not reach host: {e}"))?;
    let hello = Hello { key: key.trim().to_string(), name, lang: lang.clone() };
    writeln!(s, "{}", serde_json::to_string(&hello).unwrap()).map_err(|e| e.to_string())?;
    let mut line = String::new();
    BufReader::new(s.try_clone().unwrap()).read_line(&mut line).map_err(|e| e.to_string())?;
    let r: Reply = serde_json::from_str(&line).map_err(|_| "Host refused: key invalid or already used.".to_string())?;
    if !r.ok {
        return Err("Key invalid or already used.".into());
    }
    let h = pump(s, r.name, on);
    Ok(ChatHandle { tx: h.tx, lang })
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::sync::{Arc, Mutex};
    use std::time::Duration;

    #[test]
    fn key_is_single_use() {
        let (key, addr, slot) = host("A".into(), "en".into(), |_| {}).unwrap();
        let got = Arc::new(Mutex::new(Vec::<String>::new()));
        let g = got.clone();
        let guest = join(&addr, &key, "B".into(), "hi".into(), move |e| {
            if let ChatEvent::Message { text, .. } = e {
                g.lock().unwrap().push(text);
            }
        })
        .expect("first join works");
        std::thread::sleep(Duration::from_millis(200));
        slot.lock().unwrap().as_ref().unwrap().send("hello");
        std::thread::sleep(Duration::from_millis(200));
        assert_eq!(got.lock().unwrap().as_slice(), ["hello"]);
        drop(guest);
        // replay must fail: the listener is gone
        assert!(join(&addr, &key, "C".into(), "en".into(), |_| {}).is_err());
    }
}
