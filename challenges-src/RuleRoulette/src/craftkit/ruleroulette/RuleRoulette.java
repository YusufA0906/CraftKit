package craftkit.ruleroulette;

import java.util.HashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Random;
import java.util.UUID;
import java.util.stream.Stream;

import com.destroystokyo.paper.event.player.PlayerJumpEvent;
import net.kyori.adventure.bossbar.BossBar;
import net.kyori.adventure.key.Key;
import net.kyori.adventure.sound.Sound;
import net.kyori.adventure.text.Component;
import net.kyori.adventure.text.format.NamedTextColor;
import net.kyori.adventure.title.Title;
import org.bukkit.GameMode;
import org.bukkit.Location;
import org.bukkit.Material;
import org.bukkit.command.Command;
import org.bukkit.command.CommandSender;
import org.bukkit.entity.Player;
import org.bukkit.event.EventHandler;
import org.bukkit.event.EventPriority;
import org.bukkit.event.Listener;
import org.bukkit.event.block.BlockBreakEvent;
import org.bukkit.event.inventory.InventoryOpenEvent;
import org.bukkit.event.player.PlayerJoinEvent;
import org.bukkit.plugin.java.JavaPlugin;
import org.bukkit.scheduler.BukkitTask;

/** Every few minutes a new rule is drawn. Whoever breaks the rule of the moment loses two hearts. */
public final class RuleRoulette extends JavaPlugin implements Listener {
    private static final Component TAG = Component.text("[Rule roulette] ", NamedTextColor.AQUA);
    private static final Sound NEW = Sound.sound(Key.key("block.note_block.pling"), Sound.Source.MASTER, 1f, 1.4f);
    private static final Sound BROKE = Sound.sound(Key.key("block.note_block.bass"), Sound.Source.MASTER, 1f, 0.6f);
    private static final int STEP = 5;              // ticks between two looks at what the players are doing
    private static final int GRACE = 100;           // ticks a new rule is only shown, so it can be read
    private static final int BETWEEN = 40;          // ticks before the same player is hurt again
    private static final int STILL = 60;            // ticks without moving that count as standing still
    private static final double HURT = 4;           // two hearts

    private enum Rule {
        JUMP("No jumping", "Every jump hurts."),
        SNEAK("No sneaking", "Sneaking hurts."),
        SPRINT("No sprinting", "Sprinting hurts."),
        GRASS("Don't touch grass", "Standing on a grass block hurts."),
        LOOK_UP("Don't look up", "Looking at the sky hurts."),
        BREAK("Don't break blocks", "Every block you break hurts."),
        MOVE("Keep moving", "Standing still for three seconds hurts."),
        OPEN("Don't open anything", "Opening a chest, furnace or crafting table hurts.");

        final String title;
        final String about;

        Rule(String title, String about) {
            this.title = title;
            this.about = about;
        }
    }

    private final Random random = new Random();
    private final Map<UUID, Integer> hurtAt = new HashMap<>();
    private final Map<UUID, Location> wasAt = new HashMap<>();
    private final Map<UUID, Integer> stillFor = new HashMap<>();
    private BossBar bar;
    private BukkitTask task;
    private Rule rule;
    private int every = 180;
    private int left;
    private int ticks;
    private int since;                              // ticks since the rule was drawn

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
        if (what.equals("start") && args.length <= 2) {
            int minutes = 3;
            if (args.length == 2) {
                try {
                    minutes = Integer.parseInt(args[1]);
                } catch (NumberFormatException e) {
                    minutes = 0;
                }
                if (minutes < 1 || minutes > 60) {
                    sender.sendMessage(TAG.append(text("A rule lasts 1 to 60 minutes.")));
                    return true;
                }
            }
            stop();
            every = minutes * 60;
            bar = BossBar.bossBar(Component.empty(), 1f, BossBar.Color.BLUE, BossBar.Overlay.PROGRESS);
            for (Player p : getServer().getOnlinePlayers()) {
                p.showBossBar(bar);
            }
            task = getServer().getScheduler().runTaskTimer(this, this::step, STEP, STEP);
            getServer().broadcast(TAG.append(text("A new rule every " + minutes + (minutes == 1 ? " minute." : " minutes.")
                    + " Break it and you lose two hearts.")));
            draw();
        } else if (what.equals("skip") && args.length == 1) {
            if (task == null) {
                sender.sendMessage(TAG.append(text("It isn't running.")));
                return true;
            }
            draw();
        } else if (what.equals("stop") && args.length == 1) {
            if (task == null) {
                sender.sendMessage(TAG.append(text("It isn't running.")));
                return true;
            }
            stop();
            getServer().broadcast(TAG.append(text("Stopped. No more rules.")));
        } else {
            return false;
        }
        return true;
    }

    @Override
    public List<String> onTabComplete(CommandSender sender, Command command, String alias, String[] args) {
        if (args.length == 2 && args[0].equalsIgnoreCase("start")) {
            return Stream.of("1", "2", "5", "10").filter(s -> s.startsWith(args[1])).toList();
        }
        return args.length == 1 ? Stream.of("start", "skip", "stop").filter(s -> s.startsWith(args[0].toLowerCase(Locale.ROOT))).toList()
                : List.of();
    }

    private static Component text(String s) {
        return Component.text(s, NamedTextColor.WHITE);
    }

    private static boolean playing(Player p) {
        return (p.getGameMode() == GameMode.SURVIVAL || p.getGameMode() == GameMode.ADVENTURE) && !p.isDead();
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
        rule = null;
        hurtAt.clear();
        wasAt.clear();
        stillFor.clear();
    }

    /** Draws a rule other than the one that just ran. */
    private void draw() {
        Rule[] all = Rule.values();
        Rule next = all[random.nextInt(all.length)];
        while (next == rule) {
            next = all[random.nextInt(all.length)];
        }
        rule = next;
        left = every;
        since = 0;
        wasAt.clear();
        stillFor.clear();
        Title title = Title.title(Component.text(rule.title, NamedTextColor.AQUA), text(rule.about));
        for (Player p : getServer().getOnlinePlayers()) {
            p.showTitle(title);
            p.playSound(NEW);
        }
        getServer().broadcast(TAG.append(text("New rule: " + rule.title + ". " + rule.about)));
        show();
    }

    private void show() {
        bar.name(Component.text(rule.title + "  -  next rule in " + String.format("%d:%02d", left / 60, left % 60), NamedTextColor.AQUA));
        bar.progress(Math.max(0f, Math.min(1f, (float) left / every)));
    }

    private void step() {
        ticks += STEP;
        since += STEP;
        if (ticks % 20 == 0) {
            left--;
            if (left <= 0) {
                draw();
                return;
            }
            show();
        }
        for (Player p : getServer().getOnlinePlayers()) {
            if (playing(p) && breaking(p)) {
                broke(p);
            }
        }
    }

    /** Whether the player is breaking the rule right now, for the rules that are a state and not one action. */
    private boolean breaking(Player p) {
        switch (rule) {
            case SNEAK:
                return p.isSneaking();
            case SPRINT:
                return p.isSprinting();
            case GRASS:
                return p.getLocation().subtract(0, 0.1, 0).getBlock().getType() == Material.GRASS_BLOCK;
            case LOOK_UP:
                return p.getLocation().getPitch() < -45;
            case MOVE:
                Location now = p.getLocation();
                Location was = wasAt.put(p.getUniqueId(), now);
                boolean still = was != null && was.getWorld() == now.getWorld() && was.distanceSquared(now) < 0.01;
                int time = still ? stillFor.merge(p.getUniqueId(), STEP, Integer::sum) : 0;
                if (!still) {
                    stillFor.remove(p.getUniqueId());
                }
                return time >= STILL;
            default:
                return false;
        }
    }

    private void broke(Player p) {
        if (task == null || since < GRACE || !playing(p)) {
            return;
        }
        Integer last = hurtAt.get(p.getUniqueId());
        if (last != null && ticks - last < BETWEEN) {
            return;
        }
        hurtAt.put(p.getUniqueId(), ticks);
        p.damage(HURT);
        p.sendActionBar(Component.text("You broke the rule: " + rule.title, NamedTextColor.RED));
        p.playSound(BROKE);
    }

    @EventHandler(priority = EventPriority.MONITOR, ignoreCancelled = true)
    public void onJump(PlayerJumpEvent e) {
        if (rule == Rule.JUMP) {
            broke(e.getPlayer());
        }
    }

    @EventHandler(priority = EventPriority.MONITOR, ignoreCancelled = true)
    public void onBreak(BlockBreakEvent e) {
        if (rule == Rule.BREAK) {
            broke(e.getPlayer());
        }
    }

    @EventHandler(priority = EventPriority.MONITOR, ignoreCancelled = true)
    public void onOpen(InventoryOpenEvent e) {
        if (rule == Rule.OPEN && e.getPlayer() instanceof Player p) {
            broke(p);
        }
    }

    @EventHandler
    public void onJoin(PlayerJoinEvent e) {
        if (bar != null) {
            e.getPlayer().showBossBar(bar);
        }
    }
}
