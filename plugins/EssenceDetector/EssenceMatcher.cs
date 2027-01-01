namespace EssenceDetector
{
    using System;
    using System.Collections.Generic;
    using System.Linq;

    /// <summary>
    ///     Pure matching and classification logic for PoE 2 1.0 Essence preloads, TGT tiles,
    ///     entity metadata paths, minimap icons, stats, buffs, and rare mods.
    ///     All default preload/entity path signatures were verified against PoE 2 1.0 bundle
    ///     path_rep data (cn_prb.bin) and GameHelper2 3.0.3-CN source definitions.
    /// </summary>
    public static class EssenceMatcher
    {
        /// <summary>
        ///     Verified PoE 2 1.0 preload path fragments uniquely tied to Essence monoliths / monsters.
        /// </summary>
        public static readonly string[] DefaultPreloadIncludeFragments =
        {
            "metadata/effects/spells/monsters_effects/essence2/",
            "metadata/monsters/essencemoddaemons/",
            "metadata/effects/spells/monsters_effects/essence/monolith/",
            "metadata/effects/spells/monsters_effects/essence/monolith_pulse/",
            "metadata/terrain/tools/audiotools/endgame/essencemonoliths/",
            "metadata/miscellaneousobjects/monolith",
            "metadata/miscellaneousobjects/minimonolith",
            "art/particles/monster_particles/essence2/",
            "art/particles/monster_particles/essence/monolith/",
            "art/models/effects/monster_effects/essence/monolith_pulse/",
            "art/models/effects/essence/animation/skillgemvaalarcticarmour/prisoncloud/",
        };

        /// <summary>
        ///     Verified PoE 2 1.0 entity metadata path fragments for Essence monolith objects or daemons.
        /// </summary>
        public static readonly string[] DefaultEntityPathFragments =
        {
            "metadata/miscellaneousobjects/monolith",
            "metadata/miscellaneousobjects/minimonolith",
            "metadata/monsters/essencemoddaemons/",
            "metadata/terrain/tools/audiotools/endgame/essencemonoliths/",
        };

        /// <summary>
        ///     False-positive path fragments present in PoE 2 1.0 bundle paths that contain
        ///     "essence" or "monolith" but are NOT map Essence encounters.
        /// </summary>
        public static readonly string[] DefaultExcludeFragments =
        {
            "essencedrain",
            "essence_drain",
            "microtransactions",
            "/mtx/",
            "essencestash",
            "affinitystashes/essence",
            "uiimages",
            "currency/essence",
            "burningmonolith",
            "uberboss/monolith",
            "league_legion/monolith",
            "league_abyss/monolithicslug",
            "monolithicslug",
            "hideout/monolith",
            "hideouts/monolith",
            "hideouts/maze/tiles/mazeexitmonolith",
            "monolith_hideout",
            "ezomytecircle",
            "ezomytemonolith",
            "vipernapuatzi",
            "monolith_transition",
            "leaguedelirium",
            "questessence",
            "foundryessence",
            "breachessencedaemon",
            "logbook_prairie/objects/monolith",
            "uniquemegalith",
            "karui_totem/essence",
            "karuitotem/effects/ground_slam_essence",
            "league_delve/essence",
            "essence_coin_drop",
            "hightieressence",
            "essencetabicon",
            "essenceiconscroll",
            "essenceportal",
            "essencewings",
            "essencefootprint",
            "essences.ui",
            "immortal_call_monolith",
            "monolithoverlay",
            "monolithcrown",
            "monolithwings",
            "monolithhideout",
            "map_monolithscatterer",
        };

        // Persistent audio/effect helpers are area evidence only, not interactable crystals.
        public static bool IsDecoration(string path) =>
            path.Contains("/EssenceModDaemons/", StringComparison.OrdinalIgnoreCase) ||
            path.Contains("/AudioTools/Endgame/EssenceMonoliths/", StringComparison.OrdinalIgnoreCase);

        private static readonly (string Fragment, string DisplayName)[] EssenceTypeRules =
        {
            ("corruptedessences/delirum", "腐化·谵妄精华"),
            ("essencemoddelirium", "腐化·谵妄精华"),
            ("essencedelirium", "腐化·谵妄精华"),
            ("corruptedessences/hysteria", "腐化·歇斯底里精华"),
            ("essencemodhysteria", "腐化·歇斯底里精华"),
            ("essencehysteria", "腐化·歇斯底里精华"),
            ("corruptedessences/insanity", "腐化·错乱精华"),
            ("essencemodinsanity", "腐化·错乱精华"),
            ("essenceinsanity", "腐化·错乱精华"),
            ("horrordaemon", "腐化·恐惧精华"),
            ("essencemodhorror", "腐化·恐惧精华"),
            ("essencehorror", "腐化·恐惧精华"),
            ("attackessence", "攻击精华"),
            ("essencemodattack", "攻击精华"),
            ("essenceattack", "攻击精华"),
            ("essencebattle", "战斗精华"),
            ("attributeessence", "属性精华"),
            ("essencemodattribute", "属性精华"),
            ("essenceattribute", "属性精华"),
            ("essenceinfinite", "无尽属性精华"),
            ("casteressence", "法术精华"),
            ("essencemodcaster", "法术精华"),
            ("essencecaster", "法术精华"),
            ("essencesorcery", "巫术精华"),
            ("chaosessence", "混沌精华"),
            ("essencemodchaos", "混沌精华"),
            ("essencechaos", "混沌精华"),
            ("essenceruin", "毁灭混沌精华"),
            ("coldessence", "冰冷精华"),
            ("essencemodcold", "冰冷精华"),
            ("essencecold", "冰冷精华"),
            ("essenceice", "寒冰精华"),
            ("essencemoddefense", "防御精华"),
            ("essencedefense", "防御精华"),
            ("essencedefence", "防御精华"),
            ("essenceenhancement", "强化防御精华"),
            ("fireessence", "火焰精华"),
            ("essencemodfire", "火焰精华"),
            ("essencefire", "火焰精华"),
            ("essenceflames", "烈焰精华"),
            ("lifeessence", "生命精华"),
            ("essencemodlife", "生命精华"),
            ("essencelife", "生命精华"),
            ("essencebody", "体魄生命精华"),
            ("lightningessence", "闪电精华"),
            ("essencemodlightning", "闪电精华"),
            ("essencelightning", "闪电精华"),
            ("essenceelectricity", "雷电精华"),
            ("manaessence", "魔力精华"),
            ("essencemodmana", "魔力精华"),
            ("essencemana", "魔力精华"),
            ("essencemind", "心智魔力精华"),
            ("physicalessence", "物理精华"),
            ("essencemodphysical", "物理精华"),
            ("essencephysical", "物理精华"),
            ("essenceabrasion", "磨损物理精华"),
            ("essencemodspeed", "速度精华"),
            ("essencespeed", "速度精华"),
            ("essencehaste", "迅捷精华"),
            ("essencealacrity", "敏锐精华"),
            ("essencecrit", "暴击精华"),
            ("essence2/beastskin", "晶化精华怪"),
            ("essencestartcalm", "精华晶柱"),
            ("essencemonoliths", "精华晶柱"),
            ("monolith", "精华晶柱"),
        };

        /// <summary>
        ///     Normalizes a PoE asset/metadata path to forward-slash lowercase form.
        /// </summary>
        public static string NormalizePath(string? rawPath)
        {
            if (string.IsNullOrWhiteSpace(rawPath))
            {
                return string.Empty;
            }

            var trimmed = rawPath.Trim().Replace('\\', '/');
            var atIdx = trimmed.IndexOf('@');
            if (atIdx >= 0)
            {
                trimmed = trimmed[..atIdx];
            }

            return trimmed.ToLowerInvariant();
        }

        /// <summary>
        ///     Returns true if the normalized path hits any built-in or user exclusion rule.
        /// </summary>
        public static bool IsExcluded(string normalizedPath, IReadOnlyList<string>? customExcludes = null)
        {
            if (string.IsNullOrEmpty(normalizedPath))
            {
                return true;
            }

            for (var i = 0; i < DefaultExcludeFragments.Length; i++)
            {
                if (normalizedPath.Contains(DefaultExcludeFragments[i], StringComparison.Ordinal))
                {
                    return true;
                }
            }

            if (customExcludes != null)
            {
                for (var i = 0; i < customExcludes.Count; i++)
                {
                    var ex = customExcludes[i];
                    if (!string.IsNullOrWhiteSpace(ex) &&
                        normalizedPath.Contains(ex.Trim(), StringComparison.OrdinalIgnoreCase))
                    {
                        return true;
                    }
                }
            }

            return false;
        }

        /// <summary>
        ///     Checks whether a preloaded asset path from Core.CurrentAreaLoadedFiles indicates an Essence encounter.
        /// </summary>
        public static bool IsEssencePreloadPath(
            string? rawPath,
            IReadOnlyList<string>? customIncludes = null,
            IReadOnlyList<string>? customExcludes = null)
        {
            var norm = NormalizePath(rawPath);
            if (IsExcluded(norm, customExcludes))
            {
                return false;
            }

            for (var i = 0; i < DefaultPreloadIncludeFragments.Length; i++)
            {
                if (norm.Contains(DefaultPreloadIncludeFragments[i], StringComparison.Ordinal))
                {
                    return true;
                }
            }

            return MatchesCustomIncludes(norm, customIncludes);
        }

        /// <summary>
        ///     Checks whether a TGT tile key from AreaInstance.TgtTilesLocations indicates an Essence tile.
        /// </summary>
        public static bool IsEssenceTgtTile(
            string? rawTileKey,
            IReadOnlyList<string>? customIncludes = null,
            IReadOnlyList<string>? customExcludes = null)
        {
            var norm = NormalizePath(rawTileKey);
            if (IsExcluded(norm, customExcludes))
            {
                return false;
            }

            if (norm.Contains("essence", StringComparison.Ordinal))
            {
                return true;
            }

            return MatchesCustomIncludes(norm, customIncludes);
        }

        /// <summary>
        ///     Checks whether an entity metadata path (awake or sleeping) is an Essence monolith or daemon.
        /// </summary>
        public static bool IsEssenceEntityPath(
            string? rawPath,
            IReadOnlyList<string>? customIncludes = null,
            IReadOnlyList<string>? customExcludes = null)
        {
            var norm = NormalizePath(rawPath);
            if (IsExcluded(norm, customExcludes))
            {
                return false;
            }

            for (var i = 0; i < DefaultEntityPathFragments.Length; i++)
            {
                if (norm.Contains(DefaultEntityPathFragments[i], StringComparison.Ordinal))
                {
                    return true;
                }
            }

            return MatchesCustomIncludes(norm, customIncludes);
        }

        /// <summary>
        ///     Checks whether a MinimapIcon name indicates an Essence encounter.
        /// </summary>
        public static bool IsEssenceMinimapIcon(string? iconName)
        {
            if (string.IsNullOrWhiteSpace(iconName))
            {
                return false;
            }

            var norm = iconName.Trim().ToLowerInvariant();
            if (norm.Contains("burningmonolith", StringComparison.Ordinal) ||
                norm.Contains("legion", StringComparison.Ordinal) ||
                norm.Contains("stash", StringComparison.Ordinal) ||
                norm.Contains("expedition", StringComparison.Ordinal))
            {
                return false;
            }

            return norm.Contains("essence", StringComparison.Ordinal) ||
                   norm.Contains("monolith", StringComparison.Ordinal);
        }

        /// <summary>
        ///     Checks whether a monster mod name belongs to an Essence modifier / daemon.
        /// </summary>
        public static bool IsEssenceModName(string? modName)
        {
            if (string.IsNullOrWhiteSpace(modName))
            {
                return false;
            }

            var norm = modName.Trim().ToLowerInvariant();
            if (norm.Contains("essencedrain", StringComparison.Ordinal) ||
                norm.Contains("essence_drain", StringComparison.Ordinal))
            {
                return false;
            }

            return norm.Contains("essence", StringComparison.Ordinal) ||
                   norm.Contains("monolith", StringComparison.Ordinal);
        }

        /// <summary>
        ///     Checks whether a Buff/StatusEffect key indicates Essence monolith imprisonment.
        /// </summary>
        public static bool IsEssenceBuffName(string? buffName)
        {
            if (string.IsNullOrWhiteSpace(buffName))
            {
                return false;
            }

            var norm = buffName.Trim().ToLowerInvariant();
            if (norm.Contains("essencedrain", StringComparison.Ordinal) ||
                norm.Contains("essence_drain", StringComparison.Ordinal))
            {
                return false;
            }

            return norm.Contains("monolith", StringComparison.Ordinal) ||
                   norm.Contains("essence", StringComparison.Ordinal);
        }

        /// <summary>
        ///     Maps a matched preload path, entity path, or mod name to a readable Essence type label.
        /// </summary>
        public static string? ResolveEssenceTypeLabel(string? rawText)
        {
            var norm = NormalizePath(rawText);
            if (string.IsNullOrEmpty(norm))
            {
                return null;
            }

            for (var i = 0; i < EssenceTypeRules.Length; i++)
            {
                if (norm.Contains(EssenceTypeRules[i].Fragment, StringComparison.Ordinal))
                {
                    return EssenceTypeRules[i].DisplayName;
                }
            }

            return null;
        }

        /// <summary>
        ///     Extracts a concise readable name from a full PoE Metadata path.
        /// </summary>
        public static string ExtractShortEntityName(string? rawPath)
        {
            if (string.IsNullOrWhiteSpace(rawPath))
            {
                return "Unknown";
            }

            var trimmed = rawPath.Trim().Replace('\\', '/');
            var atIdx = trimmed.IndexOf('@');
            if (atIdx >= 0)
            {
                trimmed = trimmed[..atIdx];
            }

            var parts = trimmed.Split('/', StringSplitOptions.RemoveEmptyEntries);
            if (parts.Length == 0)
            {
                return trimmed;
            }

            var last = parts[^1];
            if (last.EndsWith(".ot", StringComparison.OrdinalIgnoreCase) ||
                last.EndsWith(".ao", StringComparison.OrdinalIgnoreCase))
            {
                last = last[..^3];
            }

            if (parts.Length >= 2 &&
                (last.Equals("Monolith", StringComparison.OrdinalIgnoreCase) ||
                 last.Length <= 4))
            {
                return $"{parts[^2]}/{last}";
            }

            return last;
        }

        /// <summary>
        ///     Filters monster mod names against the user's highlight keyword list.
        /// </summary>
        public static List<string> MatchHighlightMods(
            IEnumerable<string>? modNames,
            IReadOnlyList<string>? highlightKeywords)
        {
            var hits = new List<string>();
            if (modNames == null || highlightKeywords == null || highlightKeywords.Count == 0)
            {
                return hits;
            }

            var seen = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
            foreach (var mod in modNames)
            {
                if (string.IsNullOrWhiteSpace(mod))
                {
                    continue;
                }

                for (var i = 0; i < highlightKeywords.Count; i++)
                {
                    var kw = highlightKeywords[i];
                    if (!string.IsNullOrWhiteSpace(kw) &&
                        mod.Contains(kw.Trim(), StringComparison.OrdinalIgnoreCase) &&
                        seen.Add(mod))
                    {
                        hits.Add(mod);
                        break;
                    }
                }
            }

            return hits;
        }

        /// <summary>
        ///     Returns true if a path contains generic diagnostic keywords ("essence" or "monolith").
        /// </summary>
        public static bool IsDiagnosticCandidate(string? rawPath)
        {
            if (string.IsNullOrWhiteSpace(rawPath))
            {
                return false;
            }

            return rawPath.Contains("essence", StringComparison.OrdinalIgnoreCase) ||
                   rawPath.Contains("monolith", StringComparison.OrdinalIgnoreCase);
        }

        private static bool MatchesCustomIncludes(string normalizedPath, IReadOnlyList<string>? customIncludes)
        {
            if (customIncludes == null || customIncludes.Count == 0)
            {
                return false;
            }

            for (var i = 0; i < customIncludes.Count; i++)
            {
                var inc = customIncludes[i];
                if (!string.IsNullOrWhiteSpace(inc) &&
                    normalizedPath.Contains(inc.Trim(), StringComparison.OrdinalIgnoreCase))
                {
                    return true;
                }
            }

            return false;
        }
    }
}
