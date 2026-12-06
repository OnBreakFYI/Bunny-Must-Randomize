from dataclasses import dataclass
from Options import Choice, DefaultOnToggle, PerGameCommonOptions


class BunnyChelseaMode(Choice):
    """Complete Bunny Must Die, Chelsea and the Seven Devils, or both.
    Both characters remain playable."""
    display_name = 'Bunny/Chelsea Mode'
    option_bunny_only = 0
    option_chelsea_only = 1
    option_both = 2
    default = 2


class LogicDifficulty(Choice):
    """Easy: required sections use expected movement abilities or safer alternatives.
    Hard: some sections require difficult movement without the usual abilities."""
    display_name = 'Logic Difficulty'
    option_easy = 0
    option_hard = 1
    default = 0


class BossChecks(DefaultOnToggle):
    """Boss defeats send additional checks. Campaign completion remains required."""
    display_name = 'Bosses are Checks'


class WeaponMode(Choice):
    """Normal: vanilla pickup switching; no weapon checks.
    Normal with Checks: receive a weapon unlock, then pick it up to switch. Five checks.
    Randomized: each weapon reward switches to a different random weapon. Five checks.
    Chelsea-only campaigns use Normal weapons."""
    display_name = 'Weapon Mode'
    option_normal = 0
    option_normal_with_checks = 1
    option_randomized = 2
    default = option_normal


class DeathLink(DefaultOnToggle):
    """Share deaths with other DeathLink players."""
    display_name = 'DeathLink'


class ElixirDeathLink(DefaultOnToggle):
    """Chelsea Elixir revivals trigger DeathLink."""
    display_name = 'Elixir Revivals Send DeathLink'


@dataclass
class BunnyMustDieOptions(PerGameCommonOptions):
    bunny_chelsea_mode: BunnyChelseaMode
    logic_difficulty: LogicDifficulty
    weapon_mode: WeaponMode
    boss_checks: BossChecks
    death_link: DeathLink
    elixir_deathlink: ElixirDeathLink
