package craftkit;

import java.util.Set;
import java.util.function.Function;
import org.bukkit.Location;
import org.bukkit.Material;
import org.bukkit.entity.Player;
import org.bukkit.event.Listener;
import org.bukkit.event.player.PlayerInteractEvent;
import org.bukkit.inventory.EquipmentSlot;
import org.bukkit.inventory.ItemStack;
import org.bukkit.inventory.PlayerInventory;
import org.bukkit.inventory.meta.CompassMeta;
import org.bukkit.plugin.Plugin;
import org.bukkit.plugin.PluginManager;

// Each challenge bundles this class. Its normal listener registration starts one
// synchronous task, owned and automatically cancelled by that challenge.
public final class TrackingCompass {
    private TrackingCompass() {}

    public static void register(PluginManager manager, Listener listener, Plugin plugin) {
        manager.registerEvents(listener, plugin);
        // The original plugins finish initializing their role sets after registration.
        var scheduler = plugin.getServer().getScheduler();
        scheduler.runTask(plugin, () -> {
            try {
                var target = selector(plugin);
                scheduler.runTaskTimer(plugin, () -> {
                    for (Player player : plugin.getServer().getOnlinePlayers()) {
                        if (player.isDead()) continue;
                        Player other = target.apply(player);
                        if (other == null || !other.isOnline() || other.getWorld() != player.getWorld()) continue;
                        refresh(player.getInventory(), other.getLocation());
                    }
                }, 1L, 5L);
            } catch (ReflectiveOperationException ex) {
                plugin.getLogger().warning("Automatic compass tracking unavailable: " + ex);
            }
        });
    }

    // Resolve the original plugins' private role data once. Never cache a
    // particular target: roles, pairings and the nearest runner can all change.
    private static Function<Player, Player> selector(Plugin plugin) throws ReflectiveOperationException {
        if (plugin.getName().equals("UltimateTag")) {
            Class<?> fight = plugin.getClass().getClassLoader().loadClass("me.yusufali.ultimateTag.Fight");
            var find = fight.getMethod("getFight", Player.class);
            var started = fight.getMethod("isStarted");
            var other = fight.getMethod("getOther", Player.class);
            return player -> {
                try {
                    Object match = find.invoke(null, player);
                    return match != null && (boolean) started.invoke(match)
                            ? (Player) other.invoke(match, player) : null;
                } catch (ReflectiveOperationException ex) {
                    throw new IllegalStateException(ex);
                }
            };
        }
        String name = switch (plugin.getName()) {
            case "ManHunt" -> "hunters";
            case "AssassinHunt" -> "assassins";
            case "WorldContoller" -> "controllers";
            default -> throw new IllegalArgumentException(plugin.getName());
        };
        var field = plugin.getClass().getDeclaredField(name);
        field.setAccessible(true);
        Set<?> trackers = (Set<?>) field.get(plugin);
        return player -> {
            if (!trackers.contains(player.getUniqueId())) return null;
            Location origin = player.getLocation();
            double best = Double.MAX_VALUE;
            Player nearest = null;
            for (Player candidate : player.getWorld().getPlayers()) {
                if (trackers.contains(candidate.getUniqueId())) continue;
                double distance = origin.distanceSquared(candidate.getLocation());
                if (distance < best) {
                    best = distance;
                    nearest = candidate;
                }
            }
            return nearest;
        };
    }

    private static void refresh(PlayerInventory inventory, Location target) {
        for (int slot = 0; slot < 9; slot++) {
            ItemStack item = inventory.getItem(slot);
            if (update(item, target)) inventory.setItem(slot, item);
        }
        ItemStack offhand = inventory.getItemInOffHand();
        if (update(offhand, target)) inventory.setItemInOffHand(offhand);
    }

    public static void point(PlayerInteractEvent event, Location target) {
        EquipmentSlot hand = event.getHand();
        if (hand == null) return;
        PlayerInventory inventory = event.getPlayer().getInventory();
        ItemStack item = inventory.getItem(hand);
        if (update(item, target)) inventory.setItem(hand, item);
    }

    private static boolean update(ItemStack item, Location target) {
        if (item == null || item.getType() != Material.COMPASS
                || !(item.getItemMeta() instanceof CompassMeta meta)) return false;
        if (meta.hasLodestone()) {
            // Leave real lodestone compasses alone and avoid redundant slot packets.
            if (meta.isLodestoneTracked()) return false;
            Location last = meta.getLodestone();
            if (last != null && last.getWorld() == target.getWorld()
                    && last.getBlockX() == target.getBlockX() && last.getBlockY() == target.getBlockY()
                    && last.getBlockZ() == target.getBlockZ()) return false;
        }
        meta.setLodestone(target);
        meta.setLodestoneTracked(false);
        return item.setItemMeta(meta);
    }
}
