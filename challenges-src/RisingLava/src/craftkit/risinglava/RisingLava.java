package craftkit.risinglava;

import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Locale;
import java.util.Set;
import java.util.UUID;
import java.util.stream.Stream;

import net.kyori.adventure.bossbar.BossBar;
import net.kyori.adventure.key.Key;
import net.kyori.adventure.sound.Sound;
import net.kyori.adventure.text.Component;
import net.kyori.adventure.text.format.NamedTextColor;
import org.bukkit.GameMode;
import org.bukkit.Material;
import org.bukkit.World;
import org.bukkit.block.Block;
import org.bukkit.block.data.Levelled;
import org.bukkit.command.Command;
import org.bukkit.command.CommandSender;
import org.bukkit.entity.Player;
import org.bukkit.event.EventHandler;
import org.bukkit.event.Listener;
import org.bukkit.event.entity.PlayerDeathEvent;
import org.bukkit.event.player.PlayerJoinEvent;
import org.bukkit.event.player.PlayerQuitEvent;
import org.bukkit.event.player.PlayerRespawnEvent;
import org.bukkit.plugin.java.JavaPlugin;
import org.bukkit.scheduler.BukkitTask;

/**
 * Lava rises one layer at a time from the bottom of the world, in a square around each player. The top few layers
 * are filled and the lava flows down from there by itself. Whoever dies watches the rest; the last one alive wins.
 */
public final class RisingLava extends JavaPlugin implements Listener {
    private static final Component TAG = Component.text("[Rising lava] ", NamedTextColor.GOLD);
    private static final Sound RISE = Sound.sound(Key.key("block.lava.pop"), Sound.Source.MASTER, 1f, 0.6f);
    private static final int RADIUS = 32;       // blocks around each player that are filled
    private static final int LAYERS = 4;        // layers filled below the lava's height
    private static final int BUDGET = 3000;     // blocks looked at per tick, so the server keeps up

    /** One square around where a player stood, and how far into it the filling has come. */
    private static final class Area {
        final World world;
        final int x;
        final int z;
        int next;

        Area(World world, int x, int z) {
            this.world = world;
            this.x = x;
            this.z = z;
        }
    }

    private final ArrayDeque<Area> areas = new ArrayDeque<>();
    private final Set<UUID> alive = new HashSet<>();
    private final Set<UUID> watching = new HashSet<>();     // players this game made spectators
    private final Set<UUID> giveBack = new HashSet<>();     // ...who were away when it ended: survival when they return
    private BossBar bar;
    private BukkitTask task;
    private boolean paused;
    private boolean versus;                                 // more than one player started: the last one alive wins
    private int every = 15;
    private int left;
    private int level;
    private int ticks;

    @Override
    public void onEnable() {
        getServer().getPluginManager().registerEvents(this, this);
    }

    @Override
    public void onDisable() {
        stop();
    }

    @Override
    public boolean onCommand(CommandSender sender, Command command, String label, String[] args) {
        String what = args.length > 0 ? args[0].toLowerCase(Locale.ROOT) : "";
        if (what.equals("start") && args.length <= 3) {
            List<Player> players = playing();
            int lowest = Integer.MAX_VALUE;
            int highest = Integer.MIN_VALUE;
            for (World w : players.isEmpty() ? getServer().getWorlds() : players.stream().map(Player::getWorld).distinct().toList()) {
                lowest = Math.min(lowest, w.getMinHeight());
                highest = Math.max(highest, w.getMaxHeight() - 1);
            }
            int seconds = 15;
            int from = lowest;
            try {
                seconds = args.length > 1 ? Integer.parseInt(args[1]) : seconds;
                from = args.length > 2 ? Integer.parseInt(args[2]) : from;
            } catch (NumberFormatException e) {
                return false;
            }
            if (seconds < 1 || seconds > 600) {
                sender.sendMessage(TAG.append(text("A layer takes 1 to 600 seconds.")));
                return true;
            }
            if (from < lowest || from > highest) {
                sender.sendMessage(TAG.append(text("The starting height is " + lowest + " to " + highest + " here.")));
                return true;
            }
            stop();
            every = seconds;
            left = every;
            level = from;
            paused = false;
            for (Player p : players) {
                alive.add(p.getUniqueId());
            }
            versus = alive.size() > 1;
            bar = BossBar.bossBar(name(), 1f, BossBar.Color.RED, BossBar.Overlay.PROGRESS);
            for (Player p : getServer().getOnlinePlayers()) {
                p.showBossBar(bar);
            }
            task = getServer().getScheduler().runTaskTimer(this, this::tick, 1, 1);
            getServer().broadcast(TAG.append(text("The lava is at Y = " + level + " and rises one layer every "
                    + every + (every == 1 ? " second." : " seconds.") + (versus ? " The last one alive wins." : ""))));
        } else if (what.equals("pause") && args.length == 1) {
            if (task == null) {
                sender.sendMessage(TAG.append(text("It isn't running.")));
                return true;
            }
            paused = !paused;
            show();
            getServer().broadcast(TAG.append(text(paused ? "Paused. The lava stays where it is." : "The lava rises again.")));
        } else if (what.equals("stop") && args.length == 1) {
            if (task == null) {
                sender.sendMessage(TAG.append(text("It isn't running.")));
                return true;
            }
            stop();
            getServer().broadcast(TAG.append(text("Stopped. The lava that is there stays.")));
        } else {
            return false;
        }
        return true;
    }

    @Override
    public List<String> onTabComplete(CommandSender sender, Command command, String alias, String[] args) {
        if (args.length == 2 && args[0].equalsIgnoreCase("start")) {
            return Stream.of("5", "10", "15", "30", "60").filter(s -> s.startsWith(args[1])).toList();
        }
        if (args.length == 3 && args[0].equalsIgnoreCase("start")) {
            return Stream.of("0", "32", "64").filter(s -> s.startsWith(args[2])).toList();
        }
        return args.length == 1 ? Stream.of("start", "pause", "stop").filter(s -> s.startsWith(args[0].toLowerCase(Locale.ROOT))).toList()
                : List.of();
    }

    private static Component text(String s) {
        return Component.text(s, NamedTextColor.WHITE);
    }

    private List<Player> playing() {
        List<Player> out = new ArrayList<>();
        for (Player p : getServer().getOnlinePlayers()) {
            if ((p.getGameMode() == GameMode.SURVIVAL || p.getGameMode() == GameMode.ADVENTURE) && !p.isDead()) {
                out.add(p);
            }
        }
        return out;
    }

    private Component name() {
        return Component.text("Lava at Y = " + level + (paused ? "  (paused)" : ""), NamedTextColor.GOLD);
    }

    private void show() {
        bar.name(name());
        bar.progress(Math.max(0f, Math.min(1f, (float) left / every)));
    }

    private void stop() {
        if (task != null) {
            task.cancel();
            task = null;
        }
        if (bar != null) {
            for (Player p : getServer().getOnlinePlayers()) {
                p.hideBossBar(bar);
            }
            bar = null;
        }
        for (UUID id : watching) {
            Player p = getServer().getPlayer(id);
            if (p == null) {
                giveBack.add(id);
            } else if (p.getGameMode() == GameMode.SPECTATOR) {
                p.setGameMode(GameMode.SURVIVAL);
            }
        }
        watching.clear();
        alive.clear();
        areas.clear();
    }

    private void tick() {
        ticks++;
        if (!paused && ticks % 20 == 0) {
            left--;
            if (left <= 0) {
                left = every;
                int top = Integer.MIN_VALUE;
                for (World w : getServer().getWorlds()) {
                    top = Math.max(top, w.getMaxHeight() - 1);
                }
                if (level < top) {
                    level++;
                    for (Player p : getServer().getOnlinePlayers()) {
                        p.playSound(RISE);
                    }
                }
            }
            show();
        }
        if (ticks % 40 == 0 && areas.isEmpty()) {           // again and again: players move, and lava gets dug away
            for (Player p : playing()) {
                areas.add(new Area(p.getWorld(), p.getLocation().getBlockX(), p.getLocation().getBlockZ()));
            }
        }
        fill();
    }

    private void fill() {
        int side = 2 * RADIUS + 1;
        int budget = BUDGET;
        while (budget > 0 && !areas.isEmpty()) {
            Area a = areas.peek();
            int top = Math.min(level, a.world.getMaxHeight() - 1);
            int bottom = Math.max(level - LAYERS + 1, a.world.getMinHeight());
            while (budget > 0 && a.next < side * side && top >= bottom) {
                int x = a.x - RADIUS + a.next % side;
                int z = a.z - RADIUS + a.next / side;
                a.next++;
                budget--;
                if (!a.world.isChunkLoaded(x >> 4, z >> 4)) {
                    continue;
                }
                for (int y = bottom; y <= top; y++) {
                    budget--;
                    Block b = a.world.getBlockAt(x, y, z);
                    if (floods(b)) {
                        b.setType(Material.LAVA);
                    }
                }
            }
            if (a.next >= side * side || top < bottom) {
                areas.poll();
            }
        }
    }

    private static boolean floods(Block b) {
        Material type = b.getType();
        if (type == Material.LAVA) {                        // flowing lava becomes a full block of it
            return b.getBlockData() instanceof Levelled l && l.getLevel() != 0;
        }
        return type.isAir() || type == Material.WATER || b.isReplaceable();
    }

    /** A player is out of the game (died or left). Ends it when that decides it. */
    private void out(Player p) {
        if (task == null || !alive.remove(p.getUniqueId())) {
            return;
        }
        if (versus && alive.size() == 1) {
            Player winner = getServer().getPlayer(alive.iterator().next());
            getServer().broadcast(TAG.append(text((winner == null ? "The last player" : winner.getName())
                    + " is the last one alive and wins, with the lava at Y = " + level + ".")));
            stop();
        } else if (alive.isEmpty()) {
            getServer().broadcast(TAG.append(text("The lava won at Y = " + level + ".")));
            stop();
        } else {
            getServer().broadcast(TAG.append(text(p.getName() + " is out. " + alive.size() + " left.")));
        }
    }

    @EventHandler
    public void onDeath(PlayerDeathEvent e) {
        if (task != null && alive.contains(e.getEntity().getUniqueId())) {
            watching.add(e.getEntity().getUniqueId());
            out(e.getEntity());
        }
    }

    @EventHandler
    public void onRespawn(PlayerRespawnEvent e) {
        Player p = e.getPlayer();
        getServer().getScheduler().runTask(this, () -> {
            if (p.isOnline() && watching.contains(p.getUniqueId())) {
                p.setGameMode(GameMode.SPECTATOR);
            }
        });
    }

    @EventHandler
    public void onQuit(PlayerQuitEvent e) {
        out(e.getPlayer());
    }

    @EventHandler
    public void onJoin(PlayerJoinEvent e) {
        Player p = e.getPlayer();
        if (bar != null) {
            p.showBossBar(bar);
        }
        if (giveBack.remove(p.getUniqueId()) && p.getGameMode() == GameMode.SPECTATOR) {
            p.setGameMode(GameMode.SURVIVAL);
        }
    }
}
