package craftkit;

import java.util.Arrays;
import java.util.List;
import java.util.Locale;
import org.bukkit.command.Command;
import org.bukkit.command.CommandSender;
import org.bukkit.entity.Player;
import org.bukkit.plugin.java.JavaPlugin;

/** Base class for the imported Bukkit plugins without an argument completer. */
public abstract class ChallengeCommands extends JavaPlugin {
    protected abstract void enableChallenge();

    @Override
    @SuppressWarnings("deprecation") // Bukkit plugin.yml commands, including legacy API versions
    public final void onEnable() {
        enableChallenge();
        // WorldChanger delegates execution to a separate CommandExecutor.
        for (String name : getDescription().getCommands().keySet()) {
            var command = getCommand(name);
            if (command != null) command.setTabCompleter(this);
        }
    }

    @Override
    public List<String> onTabComplete(CommandSender sender, Command command, String alias, String[] args) {
        if (args.length == 0) return List.of();
        String name = command.getName().toLowerCase(Locale.ROOT);
        String prefix = args[args.length - 1].toLowerCase(Locale.ROOT);
        if (args.length == 1) {
            List<String> choices = switch (name) {
                case "hunter", "assassin", "siamesetrios" -> List.of("add", "remove");
                case "butontop" -> List.of("add", "remove", "swap");
                case "ultimatetag" -> List.of("add", "remove", "start");
                case "deathswap" -> List.of("add", "remove", "start", "stop");
                case "blockshuffle" -> List.of("start", "pause", "stop");
                case "gravityblocks", "gravity", "lavarain", "forcefield", "randomblocklook" -> List.of("start", "stop");
                case "blackhole" -> List.of("start", "stop", "stopworld");
                case "controller" -> List.of("add", "remove", "toggleglow");
                case "enderdragonbattle" -> List.of("set", "remove", "kit", "toggleglow");
                case "worldchanger" -> List.of("generate", "start", "stop", "clearworlds");
                case "count" -> List.of("1", "2", "5", "10");
                default -> List.of(); // /alwaysflying and /reset take no arguments
            };
            return choices.stream().filter(s -> s.startsWith(prefix)).toList();
        }

        String action = args[0].toLowerCase(Locale.ROOT);
        if (args.length == 2 && ((name.equals("blackhole") && action.equals("start"))
                || (name.equals("worldchanger") && action.equals("generate")))) {
            return List.of("1", "2", "3").stream().filter(s -> s.startsWith(prefix)).toList();
        }
        int players = switch (action) {
            case "add" -> switch (name) {
                case "siamesetrios" -> 3;
                case "deathswap", "butontop", "ultimatetag" -> 2;
                case "assassin", "hunter", "controller" -> 1;
                default -> 0;
            };
            case "remove" -> switch (name) {
                case "siamesetrios", "deathswap", "butontop", "ultimatetag", "assassin",
                        "hunter", "controller", "enderdragonbattle" -> 1;
                default -> 0;
            };
            case "start" -> name.equals("ultimatetag") ? 1 : 0;
            case "set" -> name.equals("enderdragonbattle") ? 1 : 0;
            default -> 0;
        };
        if (args.length > players + 1) return List.of();
        return getServer().getOnlinePlayers().stream()
                .filter(p -> !(sender instanceof Player viewer) || viewer.canSee(p))
                .map(Player::getName)
                .filter(n -> n.toLowerCase(Locale.ROOT).startsWith(prefix))
                .filter(n -> Arrays.stream(args, 1, args.length - 1).noneMatch(n::equalsIgnoreCase))
                .sorted(String.CASE_INSENSITIVE_ORDER).toList();
    }
}
