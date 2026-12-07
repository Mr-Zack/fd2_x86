import ghidra.app.script.GhidraScript;
import ghidra.program.model.mem.Memory;
import java.io.*;

public class DumpData extends GhidraScript {
    @Override
    public void run() throws Exception {
        Memory mem = currentProgram.getMemory();
        for (ghidra.program.model.mem.MemoryBlock b : mem.getBlocks()) {
            println("block " + b.getName() + " " + b.getStart() + " - " + b.getEnd() + " size=" + b.getSize());
        }
        // dump obj3 (0x60000, 0x34d2) if present
        try {
            byte[] buf = new byte[0x34d2];
            mem.getBytes(addr(0x60000), buf);
            FileOutputStream out = new FileOutputStream("/home/hatch/workspace/fd2_x86/analysis/obj3-2026-12-03.bin");
            out.write(buf);
            out.close();
            println("WROTE obj3 dump, " + buf.length + " bytes");
        } catch (Exception e) {
            println("obj3 read error: " + e);
        }
    }
    private ghidra.program.model.address.Address addr(long off) {
        return currentProgram.getAddressFactory().getAddress("0x" + Long.toHexString(off));
    }
}
