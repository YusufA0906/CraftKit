package craftkit.inventoryshuffle;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.List;
import java.util.Locale;
import java.util.Random;
import java.util.stream.Stream;

import net.kyori.adventure.bossbar.BossBar;
import net.kyori.adventure.key.Key;
import net.kyori.adventure.sound.Sound;
import net.kyori.adventure.text.Component;
import net.kyori.adventure.text.format.NamedTextColor;
import org.bukkit.GameMode;
import org.bukkit.command.Command;
import org.bukkit.command.CommandSender;
import org.bukkit.entity.Player;
import org.bukkit.event.EventHandler;
import org.bukkit.event.Listener;
import org.bukkit.event.player.PlayerJoinEvent;
import org.bukkit.inventory.ItemStack;
import org.bukkit.inventory.PlayerInventory;
import org.bukkit.plugin.java.JavaPlugin;
import org.bukkit.scheduler.BukkitTask;

/**
 * On a timer, every player's whole inventory (items, armour, off hand) goes to another player. A player on their
 * own gets their slots scrambled instead.
 */
public final class InventoryShuffle extends JavaPlugin implements Listener {
    private static final Component TAG = Component.text("[Inventory shuffle] ", NamedTextColor.LIGHT_PURPLE);
    private static final Sound SWAP = Sound.sound(Key.key("entity.enderman.teleport"), Sound.Source.MASTER, 1f, 1f);
    private static final Sound TICK = Sound.sound(Key.key("block.note_block.hat"), Sound.Source.MASTER, 1f, 1f);

    private final Random random = new Random();
    private BossBar bar;
    private BukkitTask task;
    private int every = 300;
    private int left;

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
            int seconds = 300;
            if (args.length == 2) {
                try {
                    seconds = Integer.parseInt(args[1]);
                } catch (NumberFormatException e) {
                    seconds = 0;
                }
                if (seconds < 10 || seconds > 3600) {
                    sender.sendMessage(TAG.append(text("The time between shuffles is 10 to 3600 seconds.")));
                    return true;
                }
            }
            stop();
            every = seconds;
            left = every;
            bar = BossBar.bossBar(name(), 1f, BossBar.Color.PURPLE, BossBar.Overlay.PROGRESS);
            for (Player p : getServer().getOnlinePlayers()) {
                p.showBossBar(bar);
            }
            task = getServer().getScheduler().runTaskTimer(this, this::second, 20, 20);
            getServer().broadcast(TAG.append(text("Inventories change hands every " + clock(every) + ".")));
        } else if (what.equals("stop") && args.length == 1) {
            if (task == null) {
                sender.sendMessage(TAG.append(text("It isn't running.")));
                return true;
            }
            stop();
            getServer().broadcast(TAG.append(text("Stopped. Everyone keeps what they have now.")));
        } else if (what.equals("now") && args.length == 1) {
            if (!shuffle()) {
                sender.sendMessage(TAG.append(text("Nobody is playing in survival, so there is nothing to shuffle.")));
            }
            if (task != null) {
                left = every;
                show();
            }
        } else {
            return false;
        }
        return true;
    }

    @Override
    public List<String> onTabComplete(CommandSender sender, Command command, String alias, String[] args) {
        if (args.length == 2 && args[0].equalsIgnoreCase("start")) {
            return Stream.of("30", "60", "120", "300").filter(s -> s.startsWith(args[1])).toList();
        }
        return args.length == 1 ? Stream.of("start", "stop", "now").filter(s -> s.startsWith(args[0].toLowerCase(Locale.ROOT))).toList()
                : List.of();
    }

    private static Component text(String s) {
        return Component.text(s, NamedTextColor.WHITE);
    }

    private static String clock(int seconds) {
        return seconds % 60 == 0 ? seconds / 60 + " min" : seconds < 60 ? seconds + " s" : seconds / 60 + " min " + seconds % 60 + " s";
    }

    private Component name() {
        return Component.text("Inventory shuffle in " + String.format("%d:%02d", left / 60, left % 60), NamedTextColor.LIGHT_PURPLE);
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
    }

    private void second() {
        left--;
        if (left <= 0) {
            shuffle();
            left = every;
        } else if (left <= 5) {
            for (Player p : getServer().getOnlinePlayers()) {
                p.playSound(TICK);
            }
        }
        show();
    }

    /** Passes the inventories on. False when nobody is playing. */
    private boolean shuffle() {
        List<Player> all = new ArrayList<>();
        for (Player p : getServer().getOnlinePlayers()) {
            if ((p.getGameMode() == GameMode.SURVIVAL || p.getGameMode() == GameMode.ADVENTURE) && !p.isDead()) {
                p.closeInventory();                             // puts what is on the cursor back first
                all.add(p);
            }
        }
        if (all.size() == 1) {
            PlayerInventory inv = all.get(0).getInventory();
            ItemStack[] slots = inv.getStorageContents();
            Collections.shuffle(Arrays.asList(slots), random);
            inv.setStorageContents(slots);
            all.get(0).sendMessage(TAG.append(text("Your inventory was scrambled.")));
        } else if (all.size() > 1) {
            Collections.shuffle(all, random);                   // a random circle: nobody gets their own back
            List<ItemStack[]> had = new ArrayList<>();
            for (Player p : all) {
                ItemStack[] items = p.getInventory().getContents();
                for (int i = 0; i < items.length; i++) {
                    items[i] = items[i] == null ? null : items[i].clone();
                }
                had.add(items);
            }
            for (int i = 0; i < all.size(); i++) {
                Player to = all.get((i + 1) % all.size());
                to.getInventory().setContents(had.get(i));
                to.sendMessage(TAG.append(text("You now have " + all.get(i).getName() + "'s inventory.")));
            }
        }
        for (Player p : all) {
            p.playSound(SWAP);
        }
        return !all.isEmpty();
    }

    @EventHandler
    public void onJoin(PlayerJoinEvent e) {
        if (bar != null) {
            e.getPlayer().showBossBar(bar);
        }
    }
}
