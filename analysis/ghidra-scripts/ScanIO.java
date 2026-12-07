import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.Address;
import ghidra.program.model.listing.Function;
import ghidra.program.model.listing.FunctionIterator;
import ghidra.program.model.listing.Instruction;
import ghidra.program.model.listing.InstructionIterator;
import ghidra.program.model.listing.Listing;
import ghidra.program.model.scalar.Scalar;
import ghidra.program.model.symbol.Reference;

import java.io.FileWriter;
import java.io.PrintWriter;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.TreeSet;

// Scan for I/O candidates: INT usage, IN/OUT ports, REP string ops per function,
// plus xrefs to key filename/API strings.
// Addresses are FLAT-project addresses (obj1 linear == flat; obj2/obj3 flat bases
// 0x4f000/0x53000 vs true 0x50000/0x60000 -- see REA-GHIDRA report).
public class ScanIO extends GhidraScript {
    private static final String OUT = "/home/hatch/workspace/fd2_x86/analysis/ghidra-io-scan-2026-12-02.txt";

    @Override
    public void run() throws Exception {
        Listing listing = currentProgram.getListing();
        PrintWriter w = new PrintWriter(new FileWriter(OUT));
        try {
            // --- 1. per-function INT / IN / OUT / REP summary ---
            w.println("=== per-function I/O summary (functions using INT, IN, OUT, CLI/STI, REP MOVS/STOS) ===");
            w.println("# func_addr ints in_ports out_ports rep_ops cli_sti");
            int nIo = 0;
            FunctionIterator fit = currentProgram.getFunctionManager().getFunctions(true);
            while (fit.hasNext()) {
                Function f = fit.next();
                TreeSet<String> ints = new TreeSet<>();
                TreeSet<String> inPorts = new TreeSet<>();
                TreeSet<String> outPorts = new TreeSet<>();
                TreeSet<String> reps = new TreeSet<>();
                boolean cliSti = false;
                InstructionIterator iit = listing.getInstructions(f.getBody(), true);
                while (iit.hasNext()) {
                    Instruction ins = iit.next();
                    String m = ins.getMnemonicString();
                    if (m.equals("INT")) {
                        Object o = ins.getOpObjects(0).length > 0 ? ins.getOpObjects(0)[0] : null;
                        if (o instanceof Scalar) {
                            ints.add(String.format("0x%02x", ((Scalar) o).getValue()));
                        } else {
                            ints.add("?");
                        }
                    } else if (m.equals("IN")) {
                        inPorts.add(portOf(ins, 1));
                    } else if (m.equals("OUT")) {
                        outPorts.add(portOf(ins, 0));
                    } else if (m.equals("CLI") || m.equals("STI")) {
                        cliSti = true;
                    }
                    if (m.startsWith("MOVS") || m.startsWith("STOS") || m.startsWith("LODS")
                            || m.startsWith("CMPS") || m.startsWith("SCAS")) {
                        reps.add(m);
                    }
                }
                if (!ints.isEmpty() || !inPorts.isEmpty() || !outPorts.isEmpty() || cliSti) {
                    nIo++;
                    w.println(f.getEntryPoint() + " " + f.getName()
                            + " ints=" + ints + " in=" + inPorts + " out=" + outPorts
                            + " rep=" + reps + " cli_sti=" + cliSti);
                }
            }
            w.println("# functions with any INT/IN/OUT/CLI/STI: " + nIo);
            w.println();

            // --- 2. detailed: every INT 0x10/0x16/0x1a/0x21/0x33 site with its function ---
            w.println("=== INT sites (intno, site addr, function) ===");
            Map<String, List<String>> intSites = new LinkedHashMap<>();
            FunctionIterator fit2 = currentProgram.getFunctionManager().getFunctions(true);
            while (fit2.hasNext()) {
                Function f = fit2.next();
                InstructionIterator iit = listing.getInstructions(f.getBody(), true);
                while (iit.hasNext()) {
                    Instruction ins = iit.next();
                    if (!ins.getMnemonicString().equals("INT")) {
                        continue;
                    }
                    Object o = ins.getOpObjects(0).length > 0 ? ins.getOpObjects(0)[0] : null;
                    String no = (o instanceof Scalar) ? String.format("0x%02x", ((Scalar) o).getValue()) : "?";
                    intSites.computeIfAbsent(no, k -> new ArrayList<>())
                            .add(ins.getAddress() + " in " + f.getEntryPoint() + " " + f.getName());
                }
            }
            for (Map.Entry<String, List<String>> e : intSites.entrySet()) {
                w.println("INT " + e.getKey() + " count=" + e.getValue().size());
                for (String s : e.getValue()) {
                    w.println("   " + s);
                }
            }
            w.println();

            // --- 3. detailed: every IN/OUT site with immediate port ---
            w.println("=== IN/OUT sites with immediate port (site addr, port, function) ===");
            FunctionIterator fit3 = currentProgram.getFunctionManager().getFunctions(true);
            while (fit3.hasNext()) {
                Function f = fit3.next();
                InstructionIterator iit = listing.getInstructions(f.getBody(), true);
                while (iit.hasNext()) {
                    Instruction ins = iit.next();
                    String m = ins.getMnemonicString();
                    if (!m.equals("IN") && !m.equals("OUT")) {
                        continue;
                    }
                    int opIdx = m.equals("IN") ? 1 : 0;
                    Object[] objs = ins.getOpObjects(opIdx);
                    if (objs.length > 0 && objs[0] instanceof Scalar) {
                        long port = ((Scalar) objs[0]).getValue();
                        w.println(ins.getAddress() + " " + m + " port=0x" + Long.toHexString(port)
                                + " in " + f.getEntryPoint() + " " + f.getName() + "   " + ins);
                    }
                }
            }
            w.println();

            // --- 4. xrefs to key strings (flat addresses) ---
            w.println("=== xrefs to key strings ===");
            long[][] keys = {
                {0x4f04eL, 0}, {0x50a43L, 0}, {0x50a4dL, 0}, {0x50a59L, 0},
                {0x50a65L, 0}, {0x50a70L, 0}, {0x50a79L, 0}, {0x51495L, 0},
                {0x4f2c5L, 0}, {0x51796L, 0}, {0x50760L, 0},
            };
            String[] names = {"FDICON.B24 @0x4f04e", "FDTXT.DAT @0x50a43", "FDOTHER.DAT @0x50a4d",
                "FDFIELD.DAT @0x50a59", "FDSHAP.DAT @0x50a65", "DATO.DAT @0x50a70",
                "FDMUS.DAT @0x50a79", "FIGANI.DAT @0x51495", "password-wrong @0x4f2c5",
                "Stack Overflow! @0x51796", "RATIONAL DOS/4G @0x50760"};
            for (int i = 0; i < keys.length; i++) {
                Address a = toAddr(keys[i][0]);
                w.println("--- " + names[i] + " ---");
                boolean any = false;
                for (Reference r : currentProgram.getReferenceManager().getReferencesTo(a)) {
                    Address from = r.getFromAddress();
                    Function cf = currentProgram.getFunctionManager().getFunctionContaining(from);
                    w.println("  from " + from + " type=" + r.getReferenceType()
                            + (cf == null ? "" : " in " + cf.getEntryPoint() + " " + cf.getName()));
                    any = true;
                }
                if (!any) {
                    w.println("  (no xrefs recorded)");
                }
            }
            w.println();
            w.println("ScanIO done");
        } finally {
            w.close();
        }
        println("ScanIO: done, wrote " + OUT);
    }

    private String portOf(Instruction ins, int opIdx) {
        Object[] objs = ins.getOpObjects(opIdx);
        if (objs.length > 0 && objs[0] instanceof Scalar) {
            return String.format("0x%x", ((Scalar) objs[0]).getValue());
        }
        return "DX";
    }
}
