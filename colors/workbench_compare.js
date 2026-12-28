// Comparisons use only frozen evaluation references. The human-facing
// annotations are separate from the exported task and the policy interface.
function studioComparisons(suites, version) {
  "use strict";
  const studies = new Map();
  const libraryLocations = new Map();

  const samePlan = (a,b) => a.planKey === b.planKey;
  const prefix = (a,b) => a.plan.length < b.plan.length &&
    a.planKey === JSON.stringify(b.plan.slice(0, a.plan.length));

  // Which variable does the change isolate? A missing value means that the
  // two prompts do not form one of the intended comparisons.
  function variable(key, a, b) {
    if (a === b) return;
    const identical = a.scene === b.scene;
    switch (key) {
      case "CUBES-COLORS":
        if (identical) return "color";
        if (a.language === b.language) return "swap";
        break;
      case "colors_core":
        if (a.language === b.language && a.level !== b.level) return "contrast";
        break;
      case "colors_questions":
        if (identical) return "target";
        break;
      case "colors_compass":
        if (identical) return "space";
        break;
      case "colors_twins":
        if (identical) return "space";
        if (a.language === b.language) return "layout";
        break;
      case "colors_order_language":
        if (identical && samePlan(a,b)) return "wording";
        if (identical && a.ref.variant === b.ref.variant) return "order";
        break;
      case "colors_length":
        if (identical && (prefix(a,b) || prefix(b,a))) return "length";
        break;
    }
  }

  for (const spec of suites) {
    const study = {
      key: spec.name, title: spec.title, scenes: [], difficulty: spec.difficulty
    };
    const groups = new Map();
    for (const split of spec.evaluations) {
      for (const row of spec.sections[split]) {
        // Some families deliberately vary the appearance or the layout.
        // Group candidates by family, then check their actual starts above.
        if (!groups.has(row.family)) groups.set(row.family, []);
        const pending = groups.get(row.family);
        const keys = Object.keys(row.variants);
        if (row.draft) {
          keys.sort((a, b) => {
            const rank = key => key === row.variant ? 0 : key === "swap" ? 2 : 1;
            return rank(a) - rank(b);
          });
        }
        for (const variant of keys) {
          const item = row.variants[variant];
          pending.push({
            ref: {version, kind:"registered", suite:spec.name, split,
                  task_id:row.task_id, variant, episode_id:item.episode_id},
            split, language:item.language, objects:item.objects || row.objects,
            scene:item.objects ? item.episode_id : row.scene, level:row.level,
            plan:item.plan, planKey:JSON.stringify(item.plan)
          });
        }
      }
    }
    for (const [family, candidates] of groups) {
      const rows = candidates.filter(a => candidates.some(b => variable(spec.name,a,b)));
      if (rows.length < 2) continue;
      // Open the reference that offers both a change of destination and
      // a change of positions. A direct link still selects its exact task.
      if (spec.name === "colors_twins") {
        const index = rows.findIndex(a => rows.every(b => a === b || variable(spec.name,a,b)));
        if (index > 0) rows.unshift(...rows.splice(index, 1));
      }
      const position = study.scenes.length;
      rows.forEach((row, a) => {
        libraryLocations.set(row.ref.episode_id, {study, position, a});
      });
      study.scenes.push({rows, family});
    }
    if (study.scenes.length) studies.set(study.key, study);
  }

  function pair({study, position = 0, a = 0, b, factor, active = "A"}) {
    const {rows} = study.scenes[position];
    const choices = study.alternatives ? study.alternatives(a) : [];
    if (!study.alternatives) {
      rows.forEach((row, id) => {
        const key = variable(study.key, rows[a], row);
        if (key) choices.push({key, id});
      });
    }
    const choice = choices.find(x => x.id === b) ||
      choices.find(x => x.key === factor) || choices[0];
    return {study, position, rows, a, b:choice.id, factor:choice.key, active, choices};
  }

  return {studies, libraryLocations, pair};
}
