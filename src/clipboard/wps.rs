//! An echo from a peer that lost the clipboard owner marker would replace the
//! local WPS selection with just the formats RustDesk knows how to transfer.
use super::{windows_wps_formats, CLIPBOARD_FORMAT_EXCEL_XML_SPREADSHEET};
use base::message_proto::{message, Clipboard, ClipboardFormat as Format, Message};
use std::time::{Duration, Instant};
use winapi::um::winuser::GetClipboardSequenceNumber;

pub(crate) struct SentCells {
    sent_at: Instant,
    sequence: u32,
    formats: Vec<(Format, bool, u128)>,
}

// Fingerprint the wire bytes, without retaining cells or decompressing data
// on the network thread. Different encodings are treated as new content.
fn fingerprint(c: &Clipboard) -> Option<(Format, bool, u128)> {
    let format = c.format.enum_value().ok()?;
    match format {
        Format::Text | Format::Html | Format::Rtf => {}
        Format::Special if c.special_name == CLIPBOARD_FORMAT_EXCEL_XML_SPREADSHEET => {}
        _ => return None,
    }
    if c.content.is_empty() {
        return None;
    }
    Some((format, c.compress, xxhash_rust::xxh3::xxh3_128(&c.content)))
}

impl SentCells {
    pub(crate) fn sent(msg: &Message) -> Option<Self> {
        let Some(message::Union::MultiClipboards(m)) = &msg.union else {
            return None;
        };
        Self::record(&m.clipboards, || {
            let seq = unsafe { GetClipboardSequenceNumber() };
            if seq == 0 || windows_wps_formats().is_none() {
                return None;
            }
            Some(seq)
        })
    }

    fn record(cells: &[Clipboard], wps_sequence: impl FnOnce() -> Option<u32>) -> Option<Self> {
        if !cells
            .iter()
            .any(|c| c.format.enum_value() == Ok(Format::Text))
            || !cells.iter().any(|c| {
                matches!(
                    c.format.enum_value(),
                    Ok(Format::Html | Format::Rtf | Format::Special)
                )
            })
        {
            return None;
        }
        Some(Self {
            sent_at: Instant::now(),
            sequence: wps_sequence()?,
            formats: cells.iter().map(fingerprint).collect::<Option<_>>()?,
        })
    }

    pub(crate) fn echoed(&self, cells: &[Clipboard]) -> bool {
        self.matches(cells, Instant::now(), unsafe {
            GetClipboardSequenceNumber()
        })
    }

    fn matches(&self, cells: &[Clipboard], now: Instant, sequence: u32) -> bool {
        // A peer may return only text, or lose some formats on a partial
        // clipboard write. Never ignore an additional format or changed data.
        now.saturating_duration_since(self.sent_at) < Duration::from_secs(2)
            && sequence == self.sequence
            && !cells.is_empty()
            && cells.len() <= self.formats.len()
            && cells
                .iter()
                .all(|c| fingerprint(c).is_some_and(|f| self.formats.contains(&f)))
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::clipboard::proto::{create_multi_clipboards, from_multi_clipboards};
    use arboard::ClipboardData;

    fn cells() -> Vec<Clipboard> {
        create_multi_clipboards(vec![
            ClipboardData::Text("A\tB\r\n".into()),
            ClipboardData::Html("<table><tr><td>A</td><td>B</td></tr></table>".repeat(30)),
        ])
        .clipboards
    }

    #[test]
    fn preserve_local_wps_cells_when_the_peer_returns_them_without_excel_xml() {
        let sent = cells();
        let copy = SentCells::record(&sent, || Some(42)).unwrap();
        let now = Instant::now();
        let mut returned = create_multi_clipboards(from_multi_clipboards(sent)).clipboards;
        returned.reverse();
        assert!(copy.matches(&returned, now, 42));
        assert!(copy.matches(&returned[1..], now, 42));
        assert!(!copy.matches(&returned, now, 43));
        assert!(!copy.matches(&returned, now + Duration::from_secs(2), 42));
        returned[0].content = b"edited".to_vec().into();
        assert!(!copy.matches(&returned, now, 42));
    }

    #[test]
    fn keep_other_applications_plain_text_and_images_syncing() {
        let sent = cells();
        assert!(SentCells::record(&sent, || None).is_none());
        assert!(SentCells::record(&sent[..1], || Some(42)).is_none());
        let copy = SentCells::record(&sent, || Some(42)).unwrap();
        let now = Instant::now();
        let image = Clipboard {
            format: Format::ImagePng.into(),
            content: b"image".to_vec().into(),
            ..Default::default()
        };
        assert!(!copy.matches(&[image.clone()], now, 42));
        assert!(!copy.matches(&[sent[0].clone(), image], now, 42));
    }
}
