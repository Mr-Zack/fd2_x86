import ghidra.program.model.symbol.Symbol;
import ghidra.program.model.symbol.SymbolIterator;
import ghidra.program.model.address.Address;
import ghidra.app.script.GhidraScript;

import java.io.FileWriter;
import java.io.PrintWriter;

// T17 round 4 (2026-12-08): resolve the real flat addresses of the
// DS-relative globals used by the battle-control functions, via the
// symbol table, and dump the bytes at those addresses.
// Targets: DAT_00001a97 (blob frame selector), DAT_00003a6d (remap
// base ptr), DAT_00003a89 (menu icon table ptr), DAT_00001e9f
// (Menu A items), DAT_00003ef2 (Menu A flags), DAT_00001646
// (per-class move-cost table), DAT_000002ad (per-class 23B table),
// DAT_00003a51 (tile array ptr), DAT_00003c1f (blob frame counter).
// Writes to ~/workspace/fd2_x86/analysis/decompile-t17d-2026-12-08.txt
public class DecompileT17d extends GhidraScript {
    private static final String OUT = "/home/hatch/workspace/fd2_x86/analysis/decompile-t17d-2026-12-08.txt";

    @Override
    public void run() throws Exception {
        String[] names = {
            "DAT_00001a97", "DAT_00003a6d", "DAT_00003a89", "DAT_00001e9f",
            "DAT_00003ef2", "DAT_00001646", "DAT_000002ad", "DAT_00003a51",
            "DAT_00003c1f", "DAT_00003a69", "DAT_00003a5d", "DAT_00003c13",
            "DAT_00003c57", "DAT_00003ab1", "DAT_00003ab5", "DAT_00003ab9",
            "DAT_00003abd", "DAT_00003a49", "DAT_00003a45", "DAT_00003beb",
        };
        try (PrintWriter w = new PrintWriter(new FileWriter(OUT))) {
            for (String name : names) {
                SymbolIterator it = currentProgram.getSymbolTable().getSymbols(name);
                boolean found = false;
                while (it.hasNext()) {
                    Symbol s = it.next();
                    Address a = s.getAddress();
                    w.println(name + " -> " + a + " (offset " + a.getOffset() + " = 0x" + Long.toHexString(a.getOffset()) + ")");
                    found = true;
                }
                if (!found) {
                    w.println(name + " -> NOT FOUND in symbol table");
                }
            }
            w.println();
            // dump bytes at the resolved addresses for the key tables
            dumpAtSymbol(w, "DAT_00001a97", 32);
            dumpAtSymbol(w, "DAT_00001646", 64);
            dumpAtSymbol(w, "DAT_00001e9f", 32);
            dumpAtSymbol(w, "DAT_00003ef2", 32);
            dumpAtSymbol(w, "DAT_00003a89", 64);
        }
        println("DecompileT17d: done");
    }

    private void dumpAtSymbol(PrintWriter w, String name, int len) throws Exception {
        SymbolIterator it = currentProgram.getSymbolTable().getSymbols(name);
        if (!it.hasNext()) {
            w.println("dump " + name + ": no symbol");
            return;
        }
        Address a = it.next().getAddress();
        w.println("===== dump " + name + " at " + a + " len=" + len + " =====");
        byte[] buf = new byte[len];
        try {
            int n = currentProgram.getMemory().getBytes(a, buf);
            if (n < 0) { w.println("getBytes returned " + n); return; }
            for (int off = 0; off < n; off += 16) {
                StringBuilder sb = new StringBuilder();
                sb.append(String.format("%06x: ", a.getOffset() + off));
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
