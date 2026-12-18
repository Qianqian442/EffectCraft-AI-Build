package com.effectcraft.windowscompat;

import java.io.IOException;
import java.io.RandomAccessFile;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;

/**
 * Bounded, read-only PE preflight for Windows AEX modules.
 *
 * This verifies that an .aex is structurally a DLL with file-backed executable code
 * before it is sent to Wine/FEXCore/Box64. It does not decode Adobe PiPL resources,
 * emulate Windows APIs, or prove that the Adobe SDK host ABI is supported.
 */
public final class AexPePreflight {
    private static final long MAX_FILE_BYTES = 64L * 1024 * 1024;
    private static final int MAX_SECTIONS = 96;
    private static final int IMAGE_FILE_DLL = 0x2000;
    private static final long IMAGE_SCN_CNT_CODE = 0x00000020L;
    private static final long IMAGE_SCN_MEM_EXECUTE = 0x20000000L;

    private AexPePreflight() {}

    public static final class Report {
        public final int machine;
        public final int bitness;
        public final int sectionCount;
        public final boolean isDll;
        public final boolean machineMatchesBitness;
        public final long entryPointRva;
        public final boolean entryPointInExecutableSection;
        public final List<String> executableSections;

        private Report(
                int machine,
                int bitness,
                int sectionCount,
                boolean isDll,
                boolean machineMatchesBitness,
                long entryPointRva,
                boolean entryPointInExecutableSection,
                List<String> executableSections) {
            this.machine = machine;
            this.bitness = bitness;
            this.sectionCount = sectionCount;
            this.isDll = isDll;
            this.machineMatchesBitness = machineMatchesBitness;
            this.entryPointRva = entryPointRva;
            this.entryPointInExecutableSection = entryPointInExecutableSection;
            this.executableSections = Collections.unmodifiableList(new ArrayList<>(executableSections));
        }

        public boolean hasExecutableCode() {
            return !executableSections.isEmpty();
        }

        public void requireLoadableCandidate() throws IOException {
            if (!isDll) {
                throw new IOException("PE COFF header does not mark this AEX as a DLL.");
            }
            if (!machineMatchesBitness) {
                throw new IOException("PE machine type and optional-header bitness do not match.");
            }
            if (!hasExecutableCode()) {
                throw new IOException("AEX contains no file-backed executable code section; metadata alone is not runnable.");
            }
            if (entryPointRva != 0 && !entryPointInExecutableSection) {
                throw new IOException("AEX entry point does not fall inside a file-backed executable section.");
            }
        }

        public String summary() {
            String machineName = machine == 0x8664 ? "x86-64" : machine == 0x014c ? "x86" : "unknown";
            return machineName
                    + " / PE" + bitness
                    + " / DLL=" + isDll
                    + " / sections=" + sectionCount
                    + " / executable=" + executableSections
                    + " / entry=0x" + Long.toHexString(entryPointRva);
        }
    }

    public static Report inspect(Path path) throws IOException {
        if (path == null || !Files.isRegularFile(path, java.nio.file.LinkOption.NOFOLLOW_LINKS)
                || Files.isSymbolicLink(path)) {
            throw new IOException("AEX preflight input is missing or unsafe.");
        }
        long fileSize = Files.size(path);
        if (fileSize < 64 || fileSize > MAX_FILE_BYTES) {
            throw new IOException("AEX file size is outside the 64-byte to 64-MiB inspection range.");
        }

        try (RandomAccessFile file = new RandomAccessFile(path.toFile(), "r")) {
            if (file.readUnsignedByte() != 'M' || file.readUnsignedByte() != 'Z') {
                throw new IOException("AEX is not a PE image: DOS MZ signature is missing.");
            }
            file.seek(0x3c);
            long peOffset = readU32(file);
            if (peOffset < 64 || peOffset > fileSize - 24) {
                throw new IOException("AEX PE header offset is outside the input file.");
            }

            file.seek(peOffset);
            if (file.readUnsignedByte() != 'P' || file.readUnsignedByte() != 'E'
                    || file.readUnsignedByte() != 0 || file.readUnsignedByte() != 0) {
                throw new IOException("AEX PE signature is invalid.");
            }

            int machine = readU16(file);
            int sectionCount = readU16(file);
            file.seek(peOffset + 20);
            int optionalHeaderSize = readU16(file);
            int characteristics = readU16(file);
            long optionalOffset = peOffset + 24;

            if (sectionCount <= 0 || sectionCount > MAX_SECTIONS) {
                throw new IOException("AEX PE section count is outside the safe inspection range.");
            }
            if (optionalHeaderSize < 2 || optionalOffset > fileSize
                    || optionalHeaderSize > fileSize - optionalOffset) {
                throw new IOException("AEX PE optional header is truncated.");
            }

            file.seek(optionalOffset);
            int magic = readU16(file);
            int bitness;
            int minimumOptionalSize;
            if (magic == 0x10b) {
                bitness = 32;
                minimumOptionalSize = 96;
            } else if (magic == 0x20b) {
                bitness = 64;
                minimumOptionalSize = 112;
            } else {
                throw new IOException(String.format(
                        java.util.Locale.ROOT, "Unsupported AEX PE optional-header magic 0x%04x.", magic));
            }
            if (optionalHeaderSize < minimumOptionalSize) {
                throw new IOException("AEX PE optional header is too short for its bitness.");
            }

            file.seek(optionalOffset + 16);
            long entryPointRva = readU32(file);
            boolean machineMatchesBitness =
                    (machine == 0x014c && bitness == 32)
                    || (machine == 0x8664 && bitness == 64);
            if (!machineMatchesBitness) {
                throw new IOException(String.format(
                        java.util.Locale.ROOT,
                        "AEX PE machine 0x%04x does not match the %d-bit optional header.",
                        machine, bitness));
            }

            long sectionTableOffset = optionalOffset + optionalHeaderSize;
            long sectionTableBytes = (long) sectionCount * 40L;
            if (sectionTableOffset > fileSize || sectionTableBytes > fileSize - sectionTableOffset) {
                throw new IOException("AEX PE section table is truncated.");
            }

            List<String> executableSections = new ArrayList<>();
            boolean entryPointInExecutableSection = false;
            for (int index = 0; index < sectionCount; index++) {
                long sectionOffset = sectionTableOffset + (long) index * 40L;
                file.seek(sectionOffset);
                byte[] header = new byte[40];
                file.readFully(header);
                ByteBuffer fields = ByteBuffer.wrap(header).order(ByteOrder.LITTLE_ENDIAN);

                byte[] rawName = new byte[8];
                System.arraycopy(header, 0, rawName, 0, 8);
                int nameLength = 0;
                while (nameLength < rawName.length && rawName[nameLength] != 0) nameLength++;
                String sectionName = new String(rawName, 0, nameLength, java.nio.charset.StandardCharsets.US_ASCII);

                long virtualSize = Integer.toUnsignedLong(fields.getInt(8));
                long virtualAddress = Integer.toUnsignedLong(fields.getInt(12));
                long rawSize = Integer.toUnsignedLong(fields.getInt(16));
                long rawOffset = Integer.toUnsignedLong(fields.getInt(20));
                long sectionFlags = Integer.toUnsignedLong(fields.getInt(36));

                boolean fileBacked = rawSize > 0
                        && rawOffset <= fileSize
                        && rawSize <= fileSize - rawOffset;
                if (rawSize > 0 && !fileBacked) {
                    throw new IOException("AEX section " + sectionName + " points outside the input file.");
                }
                boolean executable = fileBacked
                        && ((sectionFlags & IMAGE_SCN_CNT_CODE) != 0
                        || (sectionFlags & IMAGE_SCN_MEM_EXECUTE) != 0);
                if (executable) {
                    executableSections.add(sectionName.isEmpty() ? ("section-" + index) : sectionName);
                    long extent = Math.max(virtualSize, rawSize);
                    if (entryPointRva != 0
                            && entryPointRva >= virtualAddress
                            && entryPointRva < virtualAddress + extent) {
                        entryPointInExecutableSection = true;
                    }
                }
            }

            return new Report(
                    machine,
                    bitness,
                    sectionCount,
                    (characteristics & IMAGE_FILE_DLL) != 0,
                    machineMatchesBitness,
                    entryPointRva,
                    entryPointInExecutableSection,
                    executableSections);
        }
    }

    private static int readU16(RandomAccessFile file) throws IOException {
        int low = file.readUnsignedByte();
        int high = file.readUnsignedByte();
        return low | (high << 8);
    }

    private static long readU32(RandomAccessFile file) throws IOException {
        long b0 = file.readUnsignedByte();
        long b1 = file.readUnsignedByte();
        long b2 = file.readUnsignedByte();
        long b3 = file.readUnsignedByte();
        return b0 | (b1 << 8) | (b2 << 16) | (b3 << 24);
    }
}
