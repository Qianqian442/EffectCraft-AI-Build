package com.effectcraft.windowscompat;

import java.io.IOException;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.file.Files;
import java.nio.file.Path;

/** Standalone regression tests for the Android AEX PE preflight; run with java -ea. */
public final class AexPePreflightSelfTest {
    private AexPePreflightSelfTest() {}

    private static void put16(byte[] bytes, int offset, int value) {
        ByteBuffer.wrap(bytes).order(ByteOrder.LITTLE_ENDIAN).putShort(offset, (short) value);
    }

    private static void put32(byte[] bytes, int offset, long value) {
        ByteBuffer.wrap(bytes).order(ByteOrder.LITTLE_ENDIAN).putInt(offset, (int) value);
    }

    private static byte[] pe(int machine, int magic, boolean dll, String sectionName,
            long sectionFlags, long entryPoint, long rawOffset) {
        int optionalSize = magic == 0x20b ? 112 : 96;
        int sectionOffset = 0x98 + optionalSize;
        int length = (int) Math.max(0x210, rawOffset + 16);
        byte[] bytes = new byte[length];
        bytes[0] = 'M';
        bytes[1] = 'Z';
        put32(bytes, 0x3c, 0x80);
        bytes[0x80] = 'P';
        bytes[0x81] = 'E';
        bytes[0x82] = 0;
        bytes[0x83] = 0;
        put16(bytes, 0x84, machine);
        put16(bytes, 0x86, 1);
        put16(bytes, 0x94, optionalSize);
        put16(bytes, 0x96, (dll ? 0x2000 : 0) | 0x0002);
        put16(bytes, 0x98, magic);
        put32(bytes, 0x98 + 16, entryPoint);
        byte[] name = sectionName.getBytes(java.nio.charset.StandardCharsets.US_ASCII);
        System.arraycopy(name, 0, bytes, sectionOffset, Math.min(8, name.length));
        put32(bytes, sectionOffset + 8, 16);
        put32(bytes, sectionOffset + 12, 0x1000);
        put32(bytes, sectionOffset + 16, 16);
        put32(bytes, sectionOffset + 20, rawOffset);
        put32(bytes, sectionOffset + 36, sectionFlags);
        if (rawOffset >= 0 && rawOffset <= bytes.length - 16) {
            byte[] marker = new byte[] {
                'P', 'i', 'P', 'L', 0,
                'E', 'f', 'f', 'e', 'c', 't', 'M', 'a', 'i', 'n'
            };
            System.arraycopy(marker, 0, bytes, (int) rawOffset, marker.length);
        }
        return bytes;
    }

    private static Path writeTemp(byte[] bytes) throws IOException {
        Path path = Files.createTempFile("ae-aex-preflight-", ".aex");
        Files.write(path, bytes);
        return path;
    }

    private static void expectReject(Path path, String messageFragment) throws Exception {
        try {
            AexPePreflight.Report report = AexPePreflight.inspect(path);
            report.requireLoadableCandidate();
            throw new AssertionError("AEX candidate unexpectedly passed: " + report.summary());
        } catch (IOException expected) {
            if (!expected.getMessage().contains(messageFragment)) {
                throw new AssertionError("Unexpected rejection: " + expected.getMessage(), expected);
            }
        }
    }

    public static void main(String[] args) throws Exception {
        Path validX64 = writeTemp(pe(0x8664, 0x20b, true, ".text",
                0x60000020L, 0x1000, 0x200));
        try {
            AexPePreflight.Report report = AexPePreflight.inspect(validX64);
            report.requireLoadableCandidate();
            if (report.bitness != 64 || report.machine != 0x8664 || !report.hasExecutableCode()) {
                throw new AssertionError("x64 DLL with a code section was not accepted.");
            }
        } finally {
            Files.deleteIfExists(validX64);
        }

        Path validX86 = writeTemp(pe(0x014c, 0x10b, true, ".text",
                0x60000020L, 0x1000, 0x200));
        try {
            AexPePreflight.Report report = AexPePreflight.inspect(validX86);
            report.requireLoadableCandidate();
            if (report.bitness != 32 || report.machine != 0x014c) {
                throw new AssertionError("x86 DLL bitness was not preserved.");
            }
        } finally {
            Files.deleteIfExists(validX86);
        }

        Path metadataOnly = writeTemp(pe(0x8664, 0x20b, true, ".rdata",
                0x40000040L, 0, 0x200));
        try {
            expectReject(metadataOnly, "no file-backed executable code section");
        } finally {
            Files.deleteIfExists(metadataOnly);
        }

        Path notDll = writeTemp(pe(0x8664, 0x20b, false, ".text",
                0x60000020L, 0x1000, 0x200));
        try {
            expectReject(notDll, "does not mark this AEX as a DLL");
        } finally {
            Files.deleteIfExists(notDll);
        }

        Path badEntry = writeTemp(pe(0x8664, 0x20b, true, ".text",
                0x60000020L, 0x9000, 0x200));
        try {
            expectReject(badEntry, "entry point does not fall inside");
        } finally {
            Files.deleteIfExists(badEntry);
        }

        Path badSection = writeTemp(pe(0x8664, 0x20b, true, ".text",
                0x60000020L, 0x1000, 0x200));
        byte[] truncatedSection = Files.readAllBytes(badSection);
        put32(truncatedSection, 0x98 + 112 + 20, 0x400);
        Files.write(badSection, truncatedSection);
        try {
            expectReject(badSection, "points outside the input file");
        } finally {
            Files.deleteIfExists(badSection);
        }

        Path mismatch = writeTemp(pe(0x014c, 0x20b, true, ".text",
                0x60000020L, 0x1000, 0x200));
        try {
            try {
                AexPePreflight.inspect(mismatch);
                throw new AssertionError("x86 COFF with PE32+ optional header was accepted.");
            } catch (IOException expected) {
                if (!expected.getMessage().contains("does not match")) throw expected;
            }
        } finally {
            Files.deleteIfExists(mismatch);
        }

        System.out.println("AexPePreflight: 7 structural cases passed.");
    }
}
