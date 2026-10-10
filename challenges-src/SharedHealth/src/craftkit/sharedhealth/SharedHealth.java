package craftkit.sharedhealth;

import java.util.ArrayList;
import java.util.Comparator;
import java.util.List;
import java.util.Locale;
import java.util.stream.Stream;

import net.kyori.adventure.key.Key;
import net.kyori.adventure.sound.Sound;
import net.kyori.adventure.text.Component;
import net.kyori.adventure.text.format.NamedTextColor;
import org.bukkit.GameMode;
import org.bukkit.NamespacedKey;
import org.bukkit.Registry;
import org.bukkit.attribute.Attribute;
import org.bukkit.attribute.AttributeInstance;
import org.bukkit.command.Command;
import org.bukkit.command.CommandSender;
import org.bukkit.entity.Player;
import org.bukkit.event.EventHandler;
import org.bukkit.event.EventPriority;
import org.bukkit.event.Listener;
import org.bukkit.event.entity.EntityDamageEvent;
import org.bukkit.event.entity.EntityRegainHealthEvent;
import org.bukkit.event.entity.EntityRegainHealthEvent.RegainReason;
import org.bukkit.event.entity.FoodLevelChangeEvent;
import org.bukkit.event.entity.PlayerDeathEvent;
import org.bukkit.event.player.PlayerJoinEvent;
import org.bukkit.plugin.java.JavaPlugin;

/**
 * Every player in survival shares one health and hunger bar: what happens to one happens to all, and one death
 * ends the run for everyone.
 */
public final class SharedHealth extends JavaPlugin implements Listener {
    private static final Component TAG = Component.text("[Shared health] ", NamedTextColor.RED);
    private static final Sound HURT = Sound.sound(Key.key("entity.player.hurt"), Sound.Source.PLAYER, 0.6f, 1f);

    private Attribute maxHealth;
    private boolean running;

    @Override
    public void onEnable() {
        // the attribute's name differs by Minecraft version, so it is looked up rather than named in code
        maxHealth = Registry.ATTRIBUTE.get(NamespacedKey.minecraft("max_health"));
        if (maxHealth == null) {
            maxHealth = Registry.ATTRIBUTE.get(NamespacedKey.minecraft("generic.max_health"));
        }
        getServer().getPluginManager().registerEvents(this, this);
    }

    @Override
    public boolean onCommand(CommandSender sender, Command command, String label, String[] args) {
        String what = args.length == 1 ? args[0].toLowerCase(Locale.ROOT) : "";
        if (what.equals("start")) {
            if (running) {
                sender.sendMessage(TAG.append(text("It is already running.")));
                return true;
            }
            running = true;
            List<Player> all = sharing();
            if (!all.isEmpty()) {                   // everyone starts from the weakest player's bars
                double health = all.stream().mapToDouble(Player::getHealth).min().orElse(20);
                int food = all.stream().mapToInt(Player::getFoodLevel).min().orElse(20);
                for (Player p : all) {
                    p.setHealth(Math.min(health, max(p)));
                    p.setFoodLevel(food);
                }
            }
            getServer().broadcast(TAG.append(text("Everyone now shares one health and hunger bar. If one dies, all die.")));
        } else if (what.equals("stop")) {
            if (!running) {
                sender.sendMessage(TAG.append(text("It isn't running.")));
                return true;
            }
            running = false;
            getServer().broadcast(TAG.append(text("Stopped. Everyone has their own health again.")));
        } else {
            return false;
        }
        return true;
    }

    @Override
    public List<String> onTabComplete(CommandSender sender, Command command, String alias, String[] args) {
        return args.length == 1 ? Stream.of("start", "stop").filter(s -> s.startsWith(args[0].toLowerCase(Locale.ROOT))).toList()
                : List.of();
    }

    private static Component text(String s) {
        return Component.text(s, NamedTextColor.WHITE);
    }

    private static boolean counts(Player p) {
        return p.getGameMode() == GameMode.SURVIVAL || p.getGameMode() == GameMode.ADVENTURE;
    }

    /** The living players who share the bars, in an order that stays the same from one call to the next. */
    private List<Player> sharing() {
        List<Player> out = new ArrayList<>();
        for (Player p : getServer().getOnlinePlayers()) {
            if (counts(p) && !p.isDead()) {
                out.add(p);
            }
        }
        out.sort(Comparator.comparing(Player::getUniqueId));
        return out;
    }

    private double max(Player p) {
        AttributeInstance a = maxHealth == null ? null : p.getAttribute(maxHealth);
        return a == null ? 20 : a.getValue();
    }

    /** Things each player's own body does every so often count once, for the first player, not once per player. */
    private boolean countsOnce(Player p) {
        List<Player> all = sharing();
        return !all.isEmpty() && all.get(0) != p;
    }

    private void others(Player one, double health, boolean hurt) {
        for (Player p : sharing()) {
            if (p != one) {
                p.setHealth(Math.max(0.5, Math.min(health, max(p))));
                if (hurt) {
                    p.playHurtAnimation(0);
                    p.playSound(HURT);
                }
            }
        }
    }

    @EventHandler(priority = EventPriority.LOWEST, ignoreCancelled = true)
    public void onStarving(EntityDamageEvent e) {
        if (running && e.getCause() == EntityDamageEvent.DamageCause.STARVATION && e.getEntity() instanceof Player p
                && counts(p) && countsOnce(p)) {
            e.setCancelled(true);
        }
    }

    @EventHandler(priority = EventPriority.MONITOR, ignoreCancelled = true)
    public void onDamage(EntityDamageEvent e) {
        if (!running || !(e.getEntity() instanceof Player hurt) || !counts(hurt) || e.getFinalDamage() <= 0) {
            return;
        }
        double left = hurt.getHealth() - e.getFinalDamage();
        if (left > 0) {
            others(hurt, left, true);
        } else {
            // a killing blow: the death passes it on (onDeath), unless a totem saves them, and then it saves everyone
            getServer().getScheduler().runTask(this, () -> {
                if (running && hurt.isOnline() && !hurt.isDead()) {
                    others(hurt, hurt.getHealth(), true);
                }
            });
        }
    }

    @EventHandler(priority = EventPriority.LOWEST, ignoreCancelled = true)
    public void onOwnHealing(EntityRegainHealthEvent e) {
        boolean natural = e.getRegainReason() == RegainReason.SATIATED || e.getRegainReason() == RegainReason.REGEN;
        if (running && natural && e.getEntity() instanceof Player p && counts(p) && countsOnce(p)) {
            e.setCancelled(true);
        }
    }

    @EventHandler(priority = EventPriority.MONITOR, ignoreCancelled = true)
    public void onHealing(EntityRegainHealthEvent e) {
        if (running && e.getEntity() instanceof Player p && counts(p)) {
            others(p, Math.min(p.getHealth() + e.getAmount(), max(p)), false);
        }
    }

    @EventHandler(priority = EventPriority.MONITOR, ignoreCancelled = true)
    public void onFood(FoodLevelChangeEvent e) {
        if (!running || !(e.getEntity() instanceof Player fed) || !counts(fed)) {
            return;
        }
        int food = e.getFoodLevel();
        for (Player p : sharing()) {
            if (p != fed) {
                p.setFoodLevel(food);
            }
        }
        getServer().getScheduler().runTask(this, () -> {       // saturation is set after the event
            if (running && fed.isOnline()) {
                for (Player p : sharing()) {
                    if (p != fed) {
                        p.setSaturation(fed.getSaturation());
                    }
                }
            }
        });
    }

    @EventHandler(priority = EventPriority.MONITOR)
    public void onDeath(PlayerDeathEvent e) {
        Player dead = e.getEntity();
        if (!running || !counts(dead)) {
            return;
        }
        running = false;                                        // first, so the deaths below aren't passed on again
        for (Player p : sharing()) {
            if (p != dead) {
                p.setHealth(0);
            }
        }
        getServer().broadcast(TAG.append(text(dead.getName() + " died, and everyone with them. The run is over.")));
    }

    @EventHandler
    public void onJoin(PlayerJoinEvent e) {
        Player joined = e.getPlayer();
        if (!running) {
            return;
        }
        getServer().getScheduler().runTask(this, () -> {
            if (!running || !joined.isOnline() || !counts(joined) || joined.isDead()) {
                return;
            }
            for (Player p : sharing()) {
                if (p != joined) {
                    joined.setHealth(Math.max(0.5, Math.min(p.getHealth(), max(joined))));
                    joined.setFoodLevel(p.getFoodLevel());
                    break;
                }
            }
        });
    }
}
