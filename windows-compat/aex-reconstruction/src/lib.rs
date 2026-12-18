#![recursion_limit = "256"]
//! Offline PE/x86 instruction and control-flow reconstruction for desktop effect plug-ins.
//!
//! This is a static analysis aid, not a semantic Windows-to-Android compiler. It preserves the
//! original binary and produces a bounded instruction/CFG report to guide a lawful ARM64 port.
use std::collections::BTreeSet;

use iced_x86::{Decoder, DecoderOptions, FlowControl, Formatter, IntelFormatter};
use serde_json::{json, Value};

const MAX_EXECUTABLE_BYTES: usize = 64 * 1024 * 1024;
const MAX_INSTRUCTIONS: usize = 500_000;
const MAX_SECTIONS: usize = 96;

#[derive(Clone, Debug)]
struct Section {
    name: String,
    virtual_address: u32,
    virtual_size: u32,
    raw_offset: u32,
    raw_size: u32,
    characteristics: u32,
}

fn u16_at(bytes: &[u8], offset: usize) -> Option<u16> {
    Some(u16::from_le_bytes(bytes.get(offset..offset + 2)?.try_into().ok()?))
}
fn u32_at(bytes: &[u8], offset: usize) -> Option<u32> {
    Some(u32::from_le_bytes(bytes.get(offset..offset + 4)?.try_into().ok()?))
}
fn u64_at(bytes: &[u8], offset: usize) -> Option<u64> {
    Some(u64::from_le_bytes(bytes.get(offset..offset + 8)?.try_into().ok()?))
}
fn c_string(bytes: &[u8], offset: usize, limit: usize) -> String {
    let Some(tail) = bytes.get(offset..) else { return String::new() };
    let end = tail.iter().take(limit).position(|b| *b == 0).unwrap_or(tail.len().min(limit));
    String::from_utf8_lossy(&tail[..end]).into_owned()
}

fn rva_to_file(sections: &[Section], rva: u32) -> Option<usize> {
    for section in sections {
        let extent = section.virtual_size.max(section.raw_size);
        if rva >= section.virtual_address && rva < section.virtual_address.checked_add(extent)? {
            let delta = rva - section.virtual_address;
            if delta >= section.raw_size { return None; }
            return usize::try_from(section.raw_offset.checked_add(delta)?).ok();
        }
    }
    None
}

fn parse_sections(bytes: &[u8], table: usize, count: usize) -> Result<Vec<Section>, String> {
    if count == 0 || count > MAX_SECTIONS {
        return Err(format!("PE section count {count} is outside the supported range"));
    }
    let mut output = Vec::with_capacity(count);
    for index in 0..count {
        let offset = table.checked_add(index.checked_mul(40).ok_or("section offset overflow")?)
            .ok_or("section offset overflow")?;
        let header = bytes.get(offset..offset + 40).ok_or("truncated PE section table")?;
        let name_end = header[..8].iter().position(|b| *b == 0).unwrap_or(8);
        let name = String::from_utf8_lossy(&header[..name_end]).into_owned();
        let virtual_size = u32_at(header, 8).ok_or("bad section virtual size")?;
        let virtual_address = u32_at(header, 12).ok_or("bad section RVA")?;
        let raw_size = u32_at(header, 16).ok_or("bad section raw size")?;
        let raw_offset = u32_at(header, 20).ok_or("bad section raw offset")?;
        let characteristics = u32_at(header, 36).ok_or("bad section characteristics")?;
        let end = usize::try_from(raw_offset).ok().and_then(|x| x.checked_add(raw_size as usize))
            .ok_or("section raw range overflow")?;
        if raw_size > 0 && end > bytes.len() {
            return Err(format!("section {name} extends beyond the input file"));
        }
        output.push(Section { name, virtual_address, virtual_size, raw_offset, raw_size, characteristics });
    }
    Ok(output)
}

fn directory_pair(bytes: &[u8], directory_start: usize, index: usize, directory_count: u32) -> (u32, u32) {
    if index as u32 >= directory_count { return (0, 0); }
    let offset = directory_start.saturating_add(index.saturating_mul(8));
    (u32_at(bytes, offset).unwrap_or(0), u32_at(bytes, offset + 4).unwrap_or(0))
}

fn import_summary(bytes: &[u8], sections: &[Section], import_rva: u32) -> (usize, Vec<String>) {
    let Some(mut offset) = rva_to_file(sections, import_rva) else { return (0, Vec::new()) };
    let mut count = 0usize;
    let mut names = Vec::new();
    for _ in 0..4096 {
        let Some(descriptor) = bytes.get(offset..offset + 20) else { break };
        let original = u32_at(descriptor, 0).unwrap_or(0);
        let name_rva = u32_at(descriptor, 12).unwrap_or(0);
        let first_thunk = u32_at(descriptor, 16).unwrap_or(0);
        if original == 0 && name_rva == 0 && first_thunk == 0 { break; }
        if let Some(name_at) = rva_to_file(sections, name_rva) {
            let name = c_string(bytes, name_at, 260);
            if !name.is_empty() {
                count += 1;
                if names.len() < 48 { names.push(name); }
            }
        }
        offset = match offset.checked_add(20) { Some(value) => value, None => break };
    }
    (count, names)
}


/// Resolve a bounded sample of imported function names for API-compatibility planning.
fn import_symbol_summary(
    bytes: &[u8],
    sections: &[Section],
    import_rva: u32,
    bitness: u32,
) -> Vec<Value> {
    let Some(mut descriptor_at) = rva_to_file(sections, import_rva) else { return Vec::new() };
    let thunk_width = if bitness == 64 { 8usize } else { 4usize };
    let ordinal_mask = if bitness == 64 { 1u64 << 63 } else { 1u64 << 31 };
    let mut output = Vec::new();
    for _ in 0..4096 {
        let Some(descriptor) = bytes.get(descriptor_at..descriptor_at.saturating_add(20)) else { break };
        let original_thunk = u32_at(descriptor, 0).unwrap_or(0);
        let name_rva = u32_at(descriptor, 12).unwrap_or(0);
        let first_thunk = u32_at(descriptor, 16).unwrap_or(0);
        if original_thunk == 0 && name_rva == 0 && first_thunk == 0 { break; }
        let dll_at = rva_to_file(sections, name_rva);
        let dll = dll_at.map(|at| c_string(bytes, at, 260)).unwrap_or_default();
        let thunk_rva = if original_thunk != 0 { original_thunk } else { first_thunk };
        if let Some(mut thunk_at) = rva_to_file(sections, thunk_rva) {
            for _ in 0..8192 {
                let value = if thunk_width == 8 {
                    let Some(raw) = bytes.get(thunk_at..thunk_at.saturating_add(8)) else { break };
                    u64::from_le_bytes(raw.try_into().unwrap())
                } else {
                    let Some(raw) = bytes.get(thunk_at..thunk_at.saturating_add(4)) else { break };
                    u32::from_le_bytes(raw.try_into().unwrap()) as u64
                };
                if value == 0 { break; }
                let (name, ordinal) = if value & ordinal_mask != 0 {
                    (String::new(), Some((value & 0xffff) as u16))
                } else if let Ok(name_rva) = u32::try_from(value) {
                    let name_at = rva_to_file(sections, name_rva);
                    let name = name_at
                        .and_then(|at| at.checked_add(2))
                        .map(|at| c_string(bytes, at, 512))
                        .unwrap_or_default();
                    (name, None)
                } else {
                    (String::new(), None)
                };
                if !name.is_empty() || ordinal.is_some() {
                    output.push(json!({"dll": dll, "name": name, "ordinal": ordinal}));
                    if output.len() >= 8192 { return output; }
                }
                thunk_at = match thunk_at.checked_add(thunk_width) { Some(next) => next, None => break };
            }
        }
        descriptor_at = match descriptor_at.checked_add(20) { Some(next) => next, None => break };
    }
    output
}

/// Summarize PE base relocations without applying or modifying them.
fn relocation_summary(bytes: &[u8], sections: &[Section], relocation_rva: u32) -> (usize, Vec<Value>) {
    let Some(mut offset) = rva_to_file(sections, relocation_rva) else { return (0, Vec::new()) };
    let mut total = 0usize;
    let mut sample = Vec::new();
    for _ in 0..4096 {
        let Some(header) = bytes.get(offset..offset.saturating_add(8)) else { break };
        let page_rva = u32::from_le_bytes(header[0..4].try_into().unwrap());
        let block_size = u32::from_le_bytes(header[4..8].try_into().unwrap()) as usize;
        if page_rva == 0 && block_size == 0 { break; }
        if block_size < 8 || block_size % 2 != 0 || offset.saturating_add(block_size) > bytes.len() { break; }
        for entry_at in (offset + 8..offset + block_size).step_by(2) {
            let Some(raw) = u16_at(bytes, entry_at) else { break };
            let kind = raw >> 12;
            let within_page = raw & 0x0fff;
            total = total.saturating_add(1);
            if sample.len() < 2048 {
                sample.push(json!({
                    "type": kind,
                    "type_name": match kind {
                        0 => "ABSOLUTE",
                        3 => "HIGHLOW",
                        10 => "DIR64",
                        _ => "OTHER_OR_ARCH_SPECIFIC"
                    },
                    "rva": format!("0x{:08x}", page_rva.saturating_add(within_page as u32))
                }));
            }
        }
        offset = match offset.checked_add(block_size) { Some(next) => next, None => break };
    }
    (total, sample)
}

fn export_summary(bytes: &[u8], sections: &[Section], export_rva: u32) -> (usize, Vec<String>) {
    let Some(offset) = rva_to_file(sections, export_rva) else { return (0, Vec::new()) };
    let Some(directory) = bytes.get(offset..offset + 40) else { return (0, Vec::new()) };
    let count = u32_at(directory, 24).unwrap_or(0).min(65_536) as usize;
    let names_rva = u32_at(directory, 32).unwrap_or(0);
    let Some(names_at) = rva_to_file(sections, names_rva) else { return (count, Vec::new()) };
    let mut names = Vec::new();
    for i in 0..count.min(48) {
        let Some(name_rva) = u32_at(bytes, names_at + i * 4) else { break };
        if let Some(name_at) = rva_to_file(sections, name_rva) {
            let name = c_string(bytes, name_at, 260);
            if !name.is_empty() { names.push(name); }
        }
    }
    (count, names)
}

/// Parse a PE32/PE32+ file, decode executable sections and recover a bounded basic-block CFG.
pub(crate) fn reconstruct_pe(bytes: &[u8]) -> Result<Value, String> {
    if bytes.len() < 0x40 || bytes.get(..2) != Some(b"MZ") {
        return Err("input is not a DOS/PE binary".into());
    }
    let pe_offset = u32_at(bytes, 0x3c).ok_or("missing PE offset")? as usize;
    let signature = bytes.get(pe_offset..pe_offset + 4).ok_or("truncated PE signature")?;
    if signature != b"PE\0\0" { return Err("invalid PE signature".into()); }
    let coff = pe_offset + 4;
    let machine = u16_at(bytes, coff).ok_or("missing PE machine")?;
    let section_count = u16_at(bytes, coff + 2).ok_or("missing PE section count")? as usize;
    let optional_size = u16_at(bytes, coff + 16).ok_or("missing optional-header size")? as usize;
    let coff_characteristics = u16_at(bytes, coff + 18).ok_or("missing PE COFF characteristics")?;
    let is_dll = coff_characteristics & 0x2000 != 0;
    let optional = coff + 20;
    let magic = u16_at(bytes, optional).ok_or("missing PE optional-header magic")?;
    let (bitness, image_base, directory_relative, number_relative) = match magic {
        0x10b => (32, u32_at(bytes, optional + 28).ok_or("missing PE32 image base")? as u64, 96usize, 92usize),
        0x20b => (64, u64_at(bytes, optional + 24).ok_or("missing PE32+ image base")?, 112usize, 108usize),
        _ => return Err(format!("unsupported PE optional-header magic 0x{magic:04x}")),
    };
    let minimum_optional_size = if bitness == 64 { 112 } else { 96 };
    if optional_size < minimum_optional_size {
        return Err(format!("PE optional header is truncated: {optional_size} bytes, need at least {minimum_optional_size}"));
    }
    if optional.checked_add(optional_size).map_or(true, |end| end > bytes.len()) {
        return Err("PE optional header extends beyond the input file".into());
    }
    let machine_matches_bitness = matches!((machine, bitness), (0x014c, 32) | (0x8664, 64));
    if !machine_matches_bitness {
        return Err(format!("PE machine 0x{machine:04x} does not match the {bitness}-bit optional header"));
    }
    let architecture = match machine {
        0x014c => "x86",
        0x8664 => "x86-64",
        _ => "unknown",
    };
    let entry_rva = u32_at(bytes, optional + 16).ok_or("missing PE entrypoint RVA")?;
    let directory_count = u32_at(bytes, optional + number_relative).unwrap_or(0).min(16);
    let directory_start = optional + directory_relative;
    let (export_rva, _) = directory_pair(bytes, directory_start, 0, directory_count);
    let (import_rva, _) = directory_pair(bytes, directory_start, 1, directory_count);
    let (relocation_rva, _) = directory_pair(bytes, directory_start, 5, directory_count);
    let sections = parse_sections(bytes, optional + optional_size, section_count)?;
    let (import_count, imported_dlls) = import_summary(bytes, &sections, import_rva);
    let imported_symbols = import_symbol_summary(bytes, &sections, import_rva, bitness);
    let (export_count, exported_symbols) = export_summary(bytes, &sections, export_rva);
    let (relocation_count, relocation_entries) = relocation_summary(bytes, &sections, relocation_rva);

    let mut executable_bytes = 0usize;
    let mut instruction_count = 0usize;
    let mut invalid_instructions = 0usize;
    let mut branch_count = 0usize;
    let mut indirect_branches = 0usize;
    let mut leaders = BTreeSet::new();
    let mut section_reports = Vec::new();
    let mut instruction_ir = Vec::new();
    let mut formatter = IntelFormatter::new();
    let mut block_starts = Vec::new();
    let mut control_flow_edges = Vec::new();
    let mut truncated = false;

    for section in sections.iter().filter(|s| s.characteristics & 0x2000_0000 != 0 && s.raw_size > 0) {
        let start = section.raw_offset as usize;
        let end = start.checked_add(section.raw_size as usize).ok_or("executable section overflow")?;
        let code = bytes.get(start..end).ok_or("truncated executable section")?;
        executable_bytes = executable_bytes.saturating_add(code.len());
        if executable_bytes > MAX_EXECUTABLE_BYTES {
            return Err("executable sections exceed the 64 MB static-analysis budget".into());
        }
        let ip = image_base.saturating_add(section.virtual_address as u64);
        let mut decoder = Decoder::with_ip(bitness, code, ip, DecoderOptions::NONE);
        let mut local_instructions = 0usize;
        if decoder.can_decode() { leaders.insert(ip); }
        while decoder.can_decode() {
            if instruction_count >= MAX_INSTRUCTIONS {
                truncated = true;
                break;
            }
            let instruction = decoder.decode();
            local_instructions += 1;
            instruction_count += 1;
            if !instruction.is_invalid() && instruction_ir.len() < 50_000 {
                let flow_name = format!("{:?}", instruction.flow_control());
                let branch_target = if matches!(
                    instruction.flow_control(),
                    FlowControl::ConditionalBranch
                        | FlowControl::UnconditionalBranch
                        | FlowControl::IndirectBranch
                        | FlowControl::Call
                        | FlowControl::IndirectCall
                ) {
                    Some(format!("0x{:x}", instruction.near_branch_target()))
                } else {
                    None
                };
                let mut assembly = String::new();
                formatter.format(&instruction, &mut assembly);
                let operands = (0..instruction.op_count())
                    .map(|index| format!("{:?}", instruction.op_kind(index)))
                    .collect::<Vec<_>>();
                instruction_ir.push(json!({
                    "ip": format!("0x{:x}", instruction.ip()),
                    "mnemonic": format!("{:?}", instruction.mnemonic()),
                    "assembly": assembly,
                    "operand_count": instruction.op_count(),
                    "operand_kinds": operands,
                    "flow": flow_name,
                    "branch_target": branch_target,
                    "size": instruction.len(),
                    "section": section.name,
                }));
            }
            if instruction.is_invalid() {
                invalid_instructions += 1;
                continue;
            }
            let flow = instruction.flow_control();
            let next_ip = decoder.ip();
            match flow {
                FlowControl::ConditionalBranch => {
                    branch_count += 1;
                    let target = instruction.near_branch_target();
                    if target >= ip && target < ip.saturating_add(section.virtual_size.max(section.raw_size) as u64) {
                        leaders.insert(target);
                    }
                    leaders.insert(next_ip);
                    if control_flow_edges.len() < 50_000 {
                        control_flow_edges.push(json!({
                            "from": format!("0x{:x}", instruction.ip()),
                            "to": format!("0x{target:x}"),
                            "kind": "conditional_taken"
                        }));
                        control_flow_edges.push(json!({
                            "from": format!("0x{:x}", instruction.ip()),
                            "to": format!("0x{next_ip:x}"),
                            "kind": "conditional_fallthrough"
                        }));
                    }
                }
                FlowControl::UnconditionalBranch => {
                    branch_count += 1;
                    let target = instruction.near_branch_target();
                    if target >= ip && target < ip.saturating_add(section.virtual_size.max(section.raw_size) as u64) {
                        leaders.insert(target);
                    }
                    if control_flow_edges.len() < 50_000 {
                        control_flow_edges.push(json!({
                            "from": format!("0x{:x}", instruction.ip()),
                            "to": format!("0x{target:x}"),
                            "kind": "unconditional_branch"
                        }));
                    }
                }
                FlowControl::IndirectBranch => {
                    branch_count += 1;
                    indirect_branches += 1;
                    if control_flow_edges.len() < 50_000 {
                        control_flow_edges.push(json!({
                            "from": format!("0x{:x}", instruction.ip()),
                            "to": Value::Null,
                            "kind": "indirect_branch"
                        }));
                    }
                }
                FlowControl::Call | FlowControl::IndirectCall => {
                    let target = instruction.near_branch_target();
                    if target != 0 && target >= ip && target < ip.saturating_add(section.virtual_size.max(section.raw_size) as u64) {
                        leaders.insert(target);
                    }
                    leaders.insert(next_ip);
                    if control_flow_edges.len() < 50_000 {
                        if matches!(flow, FlowControl::Call) && target != 0 {
                            control_flow_edges.push(json!({
                                "from": format!("0x{:x}", instruction.ip()),
                                "to": format!("0x{target:x}"),
                                "kind": "direct_call"
                            }));
                        } else {
                            control_flow_edges.push(json!({
                                "from": format!("0x{:x}", instruction.ip()),
                                "to": Value::Null,
                                "kind": "indirect_call"
                            }));
                        }
                        control_flow_edges.push(json!({
                            "from": format!("0x{:x}", instruction.ip()),
                            "to": format!("0x{next_ip:x}"),
                            "kind": "call_fallthrough"
                        }));
                    }
                }
                FlowControl::Return | FlowControl::Interrupt | FlowControl::XbeginXabortXend => {
                    leaders.insert(next_ip);
                }
                _ => {}
            }
        }
        section_reports.push(json!({
            "name": section.name,
            "rva": format!("0x{:08x}", section.virtual_address),
            "virtual_size": section.virtual_size,
            "raw_size": section.raw_size,
            "decoded_instructions": local_instructions,
        }));
        if truncated { break; }
    }

    let block_count = leaders.len();
    block_starts.extend(leaders.iter().take(10_000).map(|address| format!("0x{address:x}")));
    let has_executable_code = executable_bytes > 0;
    let entry_point_in_executable_section = entry_rva != 0 && sections.iter().any(|section| {
        section.characteristics & 0x2000_0000 != 0
            && entry_rva >= section.virtual_address
            && entry_rva < section.virtual_address.saturating_add(section.virtual_size.max(section.raw_size))
    });
    let structural_status = if !has_executable_code {
        "metadata_only_no_executable_code"
    } else if truncated {
        "partial_static_ir"
    } else {
        "static_ir_recovered_not_native_recompiled"
    };
    let notes = if !has_executable_code {
        "no file-backed executable section; metadata-only or incomplete PE image, so no instruction reconstruction was possible"
    } else if truncated {
        "instruction cap reached; analysis is partial, not a complete rebuild"
    } else {
        "static instruction/CFG reconstruction only; no Windows API or AEX semantics are emulated"
    };
    Ok(json!({
        "format": "PE",
        "machine": format!("0x{machine:04x}"),
        "architecture": architecture,
        "bitness": bitness,
        "coff_characteristics": format!("0x{coff_characteristics:04x}"),
        "is_dll": is_dll,
        "machine_matches_bitness": machine_matches_bitness,
        "image_base": format!("0x{image_base:x}"),
        "entry_point_rva": format!("0x{entry_rva:08x}"),
        "entry_point_in_executable_section": entry_point_in_executable_section,
        "section_count": sections.len(),
        "executable_section_count": section_reports.len(),
        "has_executable_code": has_executable_code,
        "executable_bytes": executable_bytes,
        "instruction_count": instruction_count,
        "invalid_instruction_count": invalid_instructions,
        "basic_block_candidates": block_count,
        "branch_count": branch_count,
        "indirect_branch_count": indirect_branches,
        "control_flow_edge_count": control_flow_edges.len(),
        "control_flow_edges": control_flow_edges,
        "imported_dll_count": import_count,
        "imported_dlls": imported_dlls,
        "imported_symbol_count": imported_symbols.len(),
        "imported_symbols": imported_symbols,
        "exported_symbol_count": export_count,
        "exported_symbols": exported_symbols,
        "base_relocation_count": relocation_count,
        "base_relocations": relocation_entries,
        "sections": section_reports,
        "instruction_ir": instruction_ir,
        "basic_block_starts": block_starts,
        "truncated": truncated,
        "status": structural_status,
        "translation_pipeline": {
            "pe_structure": "completed",
            "import_export_and_relocation_inventory": "completed",
            "x86_x64_instruction_decode": "completed",
            "operand_and_assembly_ir": "completed",
            "control_flow_candidates": "completed",
            "windows_api_semantic_translation": "not_implemented",
            "adobe_ae_sdk_host_translation": "not_implemented",
            "arm64_recompilation": "not_implemented",
            "reference_render_validation": "required_before_success"
        },
        "notes": notes,
    }))
}


#[cfg(test)]
mod tests {
    use super::*;

    fn put_u16(bytes: &mut [u8], offset: usize, value: u16) {
        bytes[offset..offset + 2].copy_from_slice(&value.to_le_bytes());
    }

    fn put_u32(bytes: &mut [u8], offset: usize, value: u32) {
        bytes[offset..offset + 4].copy_from_slice(&value.to_le_bytes());
    }

    fn put_u64(bytes: &mut [u8], offset: usize, value: u64) {
        bytes[offset..offset + 8].copy_from_slice(&value.to_le_bytes());
    }

    fn write_section(
        bytes: &mut [u8],
        offset: usize,
        name: &[u8; 8],
        virtual_address: u32,
        raw_size: u32,
        raw_offset: u32,
        characteristics: u32,
    ) {
        bytes[offset..offset + 8].copy_from_slice(name);
        put_u32(bytes, offset + 8, raw_size);
        put_u32(bytes, offset + 12, virtual_address);
        put_u32(bytes, offset + 16, raw_size);
        put_u32(bytes, offset + 20, raw_offset);
        put_u32(bytes, offset + 36, characteristics);
    }

    fn minimal_pe(machine: u16, magic: u16, section_name: &[u8; 8], section_flags: u32) -> Vec<u8> {
        let optional_size = if magic == 0x20b { 112usize } else { 96usize };
        let mut bytes = vec![0u8; 0x210];
        bytes[0..2].copy_from_slice(b"MZ");
        put_u32(&mut bytes, 0x3c, 0x80);
        bytes[0x80..0x84].copy_from_slice(b"PE\0\0");
        let coff = 0x84;
        put_u16(&mut bytes, coff, machine);
        put_u16(&mut bytes, coff + 2, 1);
        put_u16(&mut bytes, coff + 16, optional_size as u16);
        put_u16(&mut bytes, coff + 18, 0x2002);
        let optional = coff + 20;
        put_u16(&mut bytes, optional, magic);
        put_u32(&mut bytes, optional + 16, 0x1000);
        if magic == 0x20b {
            put_u64(&mut bytes, optional + 24, 0x0000_0001_4000_0000);
            put_u32(&mut bytes, optional + 108, 0);
        } else {
            put_u32(&mut bytes, optional + 28, 0x0040_0000);
            put_u32(&mut bytes, optional + 92, 0);
        }
        let section = optional + optional_size;
        write_section(&mut bytes, section, section_name, 0x1000, 16, 0x200, section_flags);
        // Conditional branch, two fall-through NOPs, RET, then padding NOPs.
        bytes[0x200..0x210].copy_from_slice(&[
            0x75, 0x02, 0x90, 0x90, 0xC3, 0x90, 0x90, 0x90,
            0x90, 0x90, 0x90, 0x90, 0x90, 0x90, 0x90, 0x90,
        ]);
        bytes
    }

    fn pe_with_imports_exports_relocations() -> Vec<u8> {
        let optional_size = 240usize;
        let mut bytes = vec![0u8; 0x420];
        bytes[0..2].copy_from_slice(b"MZ");
        put_u32(&mut bytes, 0x3c, 0x80);
        bytes[0x80..0x84].copy_from_slice(b"PE\0\0");
        let coff = 0x84;
        put_u16(&mut bytes, coff, 0x8664);
        put_u16(&mut bytes, coff + 2, 2);
        put_u16(&mut bytes, coff + 16, optional_size as u16);
        put_u16(&mut bytes, coff + 18, 0x2002);
        let optional = coff + 20;
        put_u16(&mut bytes, optional, 0x20b);
        put_u32(&mut bytes, optional + 16, 0x1000);
        put_u64(&mut bytes, optional + 24, 0x0000_0001_4000_0000);
        put_u32(&mut bytes, optional + 108, 16);
        let directories = optional + 112;
        put_u32(&mut bytes, directories, 0x2000);
        put_u32(&mut bytes, directories + 4, 40);
        put_u32(&mut bytes, directories + 8, 0x2050);
        put_u32(&mut bytes, directories + 12, 40);
        put_u32(&mut bytes, directories + 40, 0x20F0);
        put_u32(&mut bytes, directories + 44, 10);
        let sections = optional + optional_size;
        write_section(
            &mut bytes, sections, b".text\0\0\0", 0x1000, 16, 0x200, 0x6000_0020,
        );
        write_section(
            &mut bytes, sections + 40, b".rdata\0\0", 0x2000, 0x200, 0x220, 0x4000_0040,
        );
        bytes[0x200..0x210].copy_from_slice(&[
            0x75, 0x02, 0x90, 0x90, 0xC3, 0x90, 0x90, 0x90,
            0x90, 0x90, 0x90, 0x90, 0x90, 0x90, 0x90, 0x90,
        ]);

        // Export directory: one exported symbol, EffectMain.
        put_u32(&mut bytes, 0x220 + 24, 1);
        put_u32(&mut bytes, 0x220 + 32, 0x20C0);
        put_u32(&mut bytes, 0x220 + 0xC0, 0x20D0);
        bytes[0x220 + 0xD0..0x220 + 0xD0 + 11].copy_from_slice(b"EffectMain\0");

        // Import directory: KERNEL32.dll!CreateFileW.
        put_u32(&mut bytes, 0x220 + 0x50, 0x2070);
        put_u32(&mut bytes, 0x220 + 0x5C, 0x2068);
        put_u32(&mut bytes, 0x220 + 0x60, 0x2080);
        bytes[0x220 + 0x68..0x220 + 0x68 + 13].copy_from_slice(b"KERNEL32.dll\0");
        put_u64(&mut bytes, 0x220 + 0x70, 0x2090);
        put_u16(&mut bytes, 0x220 + 0x90, 0);
        bytes[0x220 + 0x92..0x220 + 0x92 + 12].copy_from_slice(b"CreateFileW\0");

        // One DIR64 base relocation at RVA 0x1008.
        put_u32(&mut bytes, 0x220 + 0xF0, 0x1000);
        put_u32(&mut bytes, 0x220 + 0xF4, 10);
        put_u16(&mut bytes, 0x220 + 0xF8, 0xA008);
        bytes
    }

    #[test]
    fn decodes_x64_instructions_and_conditional_control_flow() {
        let bytes = minimal_pe(0x8664, 0x20b, b".text\0\0\0", 0x6000_0020);
        let report = reconstruct_pe(&bytes).expect("valid x64 PE should be analyzed");
        assert_eq!(report["architecture"], "x86-64");
        assert_eq!(report["instruction_count"], 15);
        assert_eq!(report["branch_count"], 1);
        assert_eq!(report["control_flow_edge_count"], 2);
        assert!(report["has_executable_code"].as_bool().unwrap());
        assert_eq!(report["status"], "static_ir_recovered_not_native_recompiled");
        assert_eq!(report["control_flow_edges"][0]["kind"], "conditional_taken");
    }

    #[test]
    fn decodes_x86_pe32() {
        let bytes = minimal_pe(0x014c, 0x10b, b".text\0\0\0", 0x6000_0020);
        let report = reconstruct_pe(&bytes).expect("valid x86 PE should be analyzed");
        assert_eq!(report["architecture"], "x86");
        assert_eq!(report["bitness"], 32);
        assert!(report["has_executable_code"].as_bool().unwrap());
    }

    #[test]
    fn rejects_metadata_only_aex_without_executable_code() {
        let mut bytes = minimal_pe(0x8664, 0x20b, b".rdata\0\0", 0x4000_0040);
        bytes[0x200..0x210].copy_from_slice(b"PiPL\0EffectMain\0");
        let report = reconstruct_pe(&bytes).expect("metadata-only PE still has a safe structural report");
        assert!(report["is_dll"].as_bool().unwrap());
        assert!(!report["has_executable_code"].as_bool().unwrap());
        assert_eq!(report["instruction_count"], 0);
        assert_eq!(report["status"], "metadata_only_no_executable_code");
        assert_eq!(report["notes"], "no file-backed executable section; metadata-only or incomplete PE image, so no instruction reconstruction was possible");
    }

    #[test]
    fn rejects_mismatched_machine_and_optional_header_bitness() {
        let bytes = minimal_pe(0x014c, 0x20b, b".text\0\0\0", 0x6000_0020);
        let error = reconstruct_pe(&bytes).expect_err("x86 machine must not accept a PE32+ header");
        assert!(error.contains("does not match the 64-bit optional header"));
    }

    #[test]
    fn inventories_imports_exports_and_base_relocations() {
        let bytes = pe_with_imports_exports_relocations();
        let report = reconstruct_pe(&bytes).expect("valid PE tables should be parsed");
        assert_eq!(report["imported_dll_count"], 1);
        assert_eq!(report["imported_dlls"][0], "KERNEL32.dll");
        assert_eq!(report["imported_symbol_count"], 1);
        assert_eq!(report["imported_symbols"][0]["name"], "CreateFileW");
        assert_eq!(report["exported_symbol_count"], 1);
        assert_eq!(report["exported_symbols"][0], "EffectMain");
        assert_eq!(report["base_relocation_count"], 1);
        assert_eq!(report["base_relocations"][0]["type_name"], "DIR64");
    }

    #[test]
    fn rejects_truncated_optional_header_and_section_data() {
        let mut optional_truncated = minimal_pe(0x8664, 0x20b, b".text\0\0\0", 0x6000_0020);
        put_u16(&mut optional_truncated, 0x84 + 16, 64);
        assert!(reconstruct_pe(&optional_truncated).unwrap_err().contains("optional header is truncated"));

        let mut section_truncated = minimal_pe(0x8664, 0x20b, b".text\0\0\0", 0x6000_0020);
        let section = 0x98 + 112;
        put_u32(&mut section_truncated, section + 16, 0x400);
        assert!(reconstruct_pe(&section_truncated).unwrap_err().contains("extends beyond the input file"));
    }
}
