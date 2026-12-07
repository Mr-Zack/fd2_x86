import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.*;
import ghidra.program.model.listing.*;
import ghidra.program.model.mem.Memory;
import ghidra.program.model.symbol.*;
import ghidra.util.task.TaskMonitor;
import java.io.*;
import java.util.*;

public class FindAudio extends GhidraScript {
    @Override
    public void run() throws Exception {
        String[] needles = {"FDMUS.DAT","AIL_start_sequence","AIL_init_sequence",
            "AIL_allocate_sequence_handle","AIL_set_sequence_loop_count",
            "AIL_sequence_status","AIL_install_MDI_INI","AIL_install_DIG_INI",
            "AIL_install_MDI_driver_file","AIL_install_DIG_driver_file",
            "SAMPLE.BNK","DIG.INI","MDI.INI","AIL_start_sample","AIL_set_sample_file",
            "leXMIDI sound hardware not found","AIL_register_timer","AIL_start_timer"};
        StringBuilder sb = new StringBuilder();
        Memory mem = currentProgram.getMemory();
        for (String n : needles) {
            byte[] pat = n.getBytes("ASCII");
            Address start = currentProgram.getMinAddress();
            Address end = currentProgram.getMaxAddress();
            boolean any = false;
            while (start != null && start.compareTo(end) <= 0) {
                Address a = mem.findBytes(start, end, pat, null, true, TaskMonitor.DUMMY);
                if (a == null) break;
                any = true;
                sb.append("### ").append(n).append(" @ ").append(a).append("\n");
                for (Reference r : getReferencesTo(a)) {
                    Address from = r.getFromAddress();
                    Function f = getFunctionContaining(from);
                    sb.append("    ref from ").append(from)
                      .append(" in ").append(f == null ? "?" : f.getName() + "@" + f.getEntryPoint())
                      .append(" type=").append(r.getReferenceType()).append("\n");
                    if (f != null) {
                        for (Reference cr : getReferencesTo(f.getEntryPoint())) {
                            Address cfrom = cr.getFromAddress();
                            Function cf = getFunctionContaining(cfrom);
                            sb.append("      caller ").append(cfrom)
                              .append(" in ").append(cf == null ? "?" : cf.getName() + "@" + cf.getEntryPoint()).append("\n");
                        }
                    }
                }
                if (a.equals(end)) break;
                start = a.add(1);
            }
            if (!any) sb.append("### ").append(n).append(" NOT FOUND\n");
        }
        FileWriter w = new FileWriter("/home/hatch/workspace/fd2_x86/analysis/f8-audio-xrefs-2026-12-03.txt");
        w.write(sb.toString()); w.close();
        println("WROTE f8-audio-xrefs");
    }
}
