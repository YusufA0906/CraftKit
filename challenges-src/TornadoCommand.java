package craftkit;

import java.util.List;
import org.bukkit.command.Command;
import org.bukkit.command.CommandSender;

// Tornados registers its own Command subclass and calls super for missing suggestions.
public abstract class TornadoCommand extends Command {
    protected TornadoCommand(String name) {
        super(name);
    }

    @Override
    public List<String> tabComplete(CommandSender sender, String alias, String[] args) {
        if (args.length == 0) return List.of();
        List<String> choices = switch (args.length) {
            case 1 -> List.of("spawn", "spawnFollower", "stop", "speed");
            case 2 -> args[0].equalsIgnoreCase("speed") ? List.of("0.04", "0.08", "0.12") : List.of();
            default -> List.of();
        };
        String prefix = args[args.length - 1];
        return choices.stream().filter(s -> s.regionMatches(true, 0, prefix, 0, prefix.length())).toList();
    }
}
