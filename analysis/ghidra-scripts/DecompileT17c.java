import ghidra.program.model.address.Address;
import ghidra.app.script.GhidraScript;

import java.io.FileWriter;
import java.io.PrintWriter;

// T17 round 3 (2026-12-08): dump raw data bytes for the range-blob
// animation tables and the menu icon tables:
//  - 0x1a97: 20-byte frame -> remap-table selector (FUN_00011eee)
//  - 0x3a6d: remap pointer table + remap tables (FUN_00011eee/4e016)
//  - 0x3a89: menu icon pointer table (FUN_0001741c/179d5)
//  - 0x1e9f: Menu A items (16 bytes, FUN_00016f55)
//  - 0x3ef2: Menu A flags (16 bytes, FUN_00016f55)
//  - 0x3a69: tile flag table (FUN_00011eee)
//  - 0x3a5d: tile sprite pointer table (FUN_00011eee)
// Writes to ~/workspace/fd2_x86/analysis/decompile-t17c-2026-12-08.txt
public class DecompileT17c extends GhidraScript {
    private static final String OUT = "/home/hatch/workspace/fd2_x86/analysis/decompile-t17c-2026-12-08.txt";

    @Override
    public void run() throws Exception {
        try (PrintWriter w = new PrintWriter(new FileWriter(OUT))) {
            dump(w, 0x51a97L, 64);
            dump(w, 0x53a6dL, 2048);
            dump(w, 0x53a89L, 256);
            dump(w, 0x51e9fL, 32);
            dump(w, 0x53ef2L, 32);
            dump(w, 0x53a69L, 256);
            dump(w, 0x53a5dL, 128);
            dump(w, 0x53c13L, 16);
            dump(w, 0x53c17L, 16);
            dump(w, 0x53c1fL, 16);
            dump(w, 0x53a51L, 64);
        }
        println("DecompileT17c: done");
    }

    private void dump(PrintWriter w, long va, int len) throws Exception {
        w.println("===== VA 0x" + Long.toHexString(va) + " len=" + len + " =====");
        Address a = toAddr(va);
        byte[] buf = new byte[len];
        int n = currentProgram.getMemory().getBytes(a, buf);
        if (n < 0) {
            w.println("getBytes returned " + n);
            return;
        }
        for (int off = 0; off < n; off += 16) {
            StringBuilder sb = new StringBuilder();
            sb.append(String.format("%06x: ", va + off));
            for (int i = 0; i < 16 && off + i < n; i++) {
                sb.append(String.format("%02x ", buf[off + i]));
            }
            w.println(sb.toString());
        }
        // little-endian dword view for pointer tables
        w.println("  dwords LE:");
        for (int off = 0; off + 4 <= n; off += 4) {
            long d = (buf[off] & 0xffL) | ((buf[off + 1] & 0xffL) << 8)
                    | ((buf[off + 2] & 0xffL) << 16) | ((buf[off + 3] & 0xffL) << 24);
            w.println(String.format("  +0x%04x: 0x%08x (%d)", off, d, d));
        }
        w.println();
    }
}
