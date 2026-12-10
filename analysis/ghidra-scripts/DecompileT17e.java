import ghidra.program.model.address.Address;
import ghidra.app.script.GhidraScript;

import java.io.FileWriter;
import java.io.PrintWriter;

// T17 round 5 (2026-12-08): dump raw bytes at flat VAs under the
// DS-base = 0x53000 hypothesis (calibrated from the move-cost table:
// DS 0x1646 = flat 0x54646 = file 0x7a65a, record 0 all-ones).
// Targets (flat = 0x53000 + DS):
//  - 0x54e9f: Menu A items (DS 0x1e9f, 16 bytes)
//  - 0x54ed5: p2 items (DS 0x1ed5, 16 bytes)
//  - 0x54a97: blob frame selector (DS 0x1a97, 32 bytes)
//  - 0x54646: move-cost cat0 (DS 0x1646, 64 bytes, sanity check)
//  - 0x532ad: 23-byte per-class table (DS 0x2ad, 64 bytes)
//  - 0x54a97+0x14: also dump 0x54ab7 (20 more bytes)
// Writes to ~/workspace/fd2_x86/analysis/decompile-t17e-2026-12-08.txt
public class DecompileT17e extends GhidraScript {
    private static final String OUT = "/home/hatch/workspace/fd2_x86/analysis/decompile-t17e-2026-12-08.txt";

    @Override
    public void run() throws Exception {
        try (PrintWriter w = new PrintWriter(new FileWriter(OUT))) {
            dump(w, 0x54e9fL, 32);
            dump(w, 0x54ed5L, 32);
            dump(w, 0x54a97L, 64);
            dump(w, 0x54646L, 128);
            dump(w, 0x532adL, 128);
        }
        println("DecompileT17e: done");
    }

    private void dump(PrintWriter w, long va, int len) throws Exception {
        w.println("===== VA 0x" + Long.toHexString(va) + " len=" + len + " =====");
        Address a = toAddr(va);
        byte[] buf = new byte[len];
        try {
            int n = currentProgram.getMemory().getBytes(a, buf);
            if (n < 0) { w.println("getBytes returned " + n); return; }
            for (int off = 0; off < n; off += 16) {
                StringBuilder sb = new StringBuilder();
                sb.append(String.format("%06x: ", va + off));
                for (int i = 0; i < 16 && off + i < n; i++) {
                    sb.append(String.format("%02x ", buf[off + i]));
                }
                w.println(sb.toString());
            }
            w.println("  dwords LE:");
            for (int off = 0; off + 4 <= n; off += 4) {
                long d = (buf[off] & 0xffL) | ((buf[off + 1] & 0xffL) << 8)
                        | ((buf[off + 2] & 0xffL) << 16) | ((buf[off + 3] & 0xffL) << 24);
                w.println(String.format("  +0x%04x: 0x%08x (%d)", off, d, d));
            }
        } catch (Exception e) {
            w.println("EXCEPTION: " + e);
        }
        w.println();
    }
}
