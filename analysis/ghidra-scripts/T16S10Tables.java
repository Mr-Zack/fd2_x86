import ghidra.app.decompiler.DecompInterface;
import ghidra.app.decompiler.DecompileResults;
import ghidra.program.model.address.Address;
import ghidra.program.model.listing.Function;
import ghidra.program.model.listing.Listing;
import ghidra.program.model.mem.Memory;
import ghidra.app.script.GhidraScript;
import java.io.FileWriter;
import java.io.PrintWriter;

// T16 s10 trigger investigation: dump event/scene function tables and
// decompile the functions containing the 9 "current-entry sub 10" dialogue
// call sites (call 0x15f84 with dat_ptr=[0x3a79], id=10).
public class T16S10Tables extends GhidraScript {
    private static final String OUT = "/tmp/t16-s10-tables.txt";
    private static final long[] SITES = {
        0x307cdL, 0x309c2L, 0x330cfL, 0x33e11L, 0x34863L,
        0x34fffL, 0x351f1L, 0x354b6L, 0x35816L
    };

    @Override
    public void run() throws Exception {
        PrintWriter w = new PrintWriter(new FileWriter(OUT));
        Memory mem = currentProgram.getMemory();
        // --- dump u32 tables at DAT_00001b19 (hooks, 30), DAT_00001b91 (events, 90), DAT_00001d71 (scenes, 60)
        // (DS base 0x50000, so flat 0x51b19 / 0x51b91 / 0x51d71)
        // Data object (obj 2) reloc base is 0x50000, so DS:0x1b19 is flat 0x51b19, etc.
        long[][] tables = { {0x51b19L, 30}, {0x51b91L, 90}, {0x51d71L, 60} };
        String[] names = { "hooks", "events", "scenes" };
        for (int t = 0; t < tables.length; t++) {
            w.println("=== " + names[t] + " table @0x" + Long.toHexString(tables[t][0]) + " ===");
            for (int i = 0; i < tables[t][1]; i++) {
                Address a = toAddr(tables[t][0] + 4L * i);
                try {
                    byte[] buf = new byte[4];
                    mem.getBytes(a, buf);
                    long val = ((buf[0] & 0xffL)) | ((buf[1] & 0xffL) << 8)
                             | ((buf[2] & 0xffL) << 16) | ((buf[3] & 0xffL) << 24);
                    w.println(names[t] + "[" + i + "] file=0x" + Long.toHexString(val)
                            + " runtime=0x" + Long.toHexString(val + 0x10000L));
                } catch (Exception e) {
                    w.println(names[t] + "[" + i + "] EXCEPTION " + e);
                }
            }
        }
        // --- containing function for each call site + decompile it
        DecompInterface decomp = new DecompInterface();
        decomp.openProgram(currentProgram);
        Listing listing = currentProgram.getListing();
        for (long s : SITES) {
            Address a = toAddr(s);
            Function f = listing.getFunctionContaining(a);
            w.println("=== call site runtime 0x" + Long.toHexString(s) + " ===");
            if (f == null) {
                w.println("containing function: NONE");
                continue;
            }
            w.println("containing function: " + f.getName() + " [" + f.getEntryPoint() + " - " + f.getBody().getMaxAddress() + "]");
            DecompileResults res = decomp.decompileFunction(f, 60, monitor);
            if (res != null && res.getDecompiledFunction() != null) {
                w.println(res.getDecompiledFunction().getC());
            } else {
                w.println("decompile FAILED: " + (res == null ? "null" : res.getErrorMessage()));
            }
        }
        decomp.dispose();
        w.close();
    }
}
