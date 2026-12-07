import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.Address;
import ghidra.program.model.listing.Function;
import ghidra.program.model.symbol.SourceType;

// Pre-analysis script: seed disassembly at the LE entry point.
// Mapping (see analysis/REA-GHIDRA-2026-12-02.md):
//   data pages file [0x36014, 0x7c4e6) loaded flat at base 0x10000 (obj1 base)
//   LE EIP = 0x2ccb4 (offset within obj1) -> Ghidra address 0x10000 + 0x2ccb4 = 0x3ccb4
//   file offset of entry = 0x36014 + 0x2ccb4 = 0x62cc8 (jmp over WATCOM banner to 0x62d42)
public class EntrySetup extends GhidraScript {
    @Override
    public void run() throws Exception {
        Address entry = toAddr(0x3ccb4);
        println("EntrySetup: disassembling entry at " + entry);
        disassemble(entry);
        Function f = createFunction(entry, "_cstart_entry");
        if (f != null) {
            println("EntrySetup: created function " + f.getName() + " at " + f.getEntryPoint()
                    + " body=" + f.getBody());
        } else {
            println("EntrySetup: FAILED to create function at " + entry);
        }
        createLabel(toAddr(0x10000), "OBJ1_START", true, SourceType.USER_DEFINED);
        createLabel(toAddr(0x4f000), "OBJ2_PAGES_FLAT", true, SourceType.USER_DEFINED);
        createLabel(toAddr(0x53000), "OBJ3_PAGES_FLAT", true, SourceType.USER_DEFINED);
        println("EntrySetup: done");
    }
}
