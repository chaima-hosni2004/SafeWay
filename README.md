# SafeWay — Guidage d'évacuation intelligent — bâtiment intelligent (sujet 20)

SafeWay accompagne les occupants vers une sortie ou une zone refuge en adaptant les consignes
à la situation du bâtiment, à la position estimée et au profil de mobilité.

IHM pervasive et sensible au contexte : le système capte la situation du bâtiment (fumée, issues, densité des sorties),
l'état de l'occupant (position, profil) et de son téléphone (réseau, batterie), puis **adapte l'itinéraire et l'interface**.
Les capteurs sont **simulés** sur le PC.

## Lancer (Python 3.10+)

```bash
pip install -r requirements.txt
python -m uvicorn app.main:app --reload
```

- Application occupant (le « téléphone ») : http://localhost:8000/
- Supervision du bâtiment : http://localhost:8000/supervision
- Tests : `python -m pytest -q tests`

Les pages occupant et supervision sont liées dans leur navigation. L’outil de simulation est indépendant
de l’application et sert uniquement à générer des événements de test ; il reste accessible pour les essais
à http://localhost:8000/simulator.

## Architecture (correspond au TD 3)

| Couche | Fichier | Rôle |
|---|---|---|
| Sources de contexte simulées | `static/simulator.js` | Publient des messages sur des topics de type MQTT (`sensors/smoke/SC2`...) |
| Bus d'événements | `app/bus.py` | Équivalent d'un broker MQTT sur le serveur edge (jokers `+` et `#`) |
| Base de contexte | `app/world.py` | `ContextManager` : met à jour l'état courant, qualité du contexte (RSSI → confiance) |
| Raisonnement | `app/rules.py` | Moteur de règles ECA (R0 à R10), hystérésis, vue adaptée |
| Routage | `app/routing.py`, `app/building.py` | Graphe du bâtiment, Dijkstra, consignes pas à pas |
| Notification | `app/main.py` | API REST + WebSocket : pousse l'état à toutes les IHM |
| IHM occupant | `static/occupant.*` | Profil, plan, consigne, voix, vibration, contraste, hors-ligne, FR/EN |
| IHM de supervision | `static/supervision.*` | État du bâtiment, journal et besoins d’assistance |

Cycle d'adaptation (CADA) : collecte (capteurs → bus) → analyse (mémoire d'hystérésis, conditions) →
décision (règles de planification + routage) → action (règles de présentation → vue de l'IHM).

## Règles ECA

Les règles sont disponibles dans l’API `GET /api/rules` et appliquées automatiquement par le moteur. Exemples : R1 zone dangereuse (exclure et recalculer),
R3 sortie saturée (80 % / 60 %, hystérésis), R4 profil PMR (escaliers exclus, zone refuge, besoin d'assistance affiché à la supervision),
R5 position incertaine (consignes générales, jamais de fausse certitude), R7 visibilité réduite (règle de sécurité
prioritaire sur le mode silencieux R6), R10 mode hors-ligne (plan en cache).

## Déroulé de démonstration (soutenance)

1. Ouvrir l’application occupant et la supervision, puis lancer un scénario depuis le laboratoire. Cliquer **S1** : l'alarme se déclenche, l'escalier C est enfumé, l'itinéraire passe par B.
2. **S2** : occupant en fauteuil à l'étage 2 → zone refuge, escaliers exclus.
3. **S3** : feu en C3 et SC2, balises HS + réseau coupé : le téléphone explique l'incertitude et demande de confirmer la zone ; le simulateur affiche séparément le trajet calculé depuis la position réelle (vers B si le passage reste sûr).
4. **S4** : sortie C saturée → autre sortie recommandée. Remonter la densité à 70 % puis 50 % montre l'hystérésis.
5. Activer le profil PMR pendant une alerte : la supervision affiche le besoin d’assistance à coordonner.
6. **S5** : fumée en C3 et SC2, passages B bloqués → guidage vers le refuge R3 si accessible.
7. **S6** : C3 enfumé, accès B3 et SC3 bloqués → aucun trajet sûr ; position signalée à la supervision, sans chemin inventé.
8. Observer l’interface occupant et la supervision pour vérifier les adaptations déclenchées par chaque scénario.

Dans le simulateur, **Marche automatique** suit uniquement les étapes adjacentes d'un trajet sûr calculé depuis la position réelle. Elle s'arrête à la sortie, au refuge ou si aucun passage sûr n'existe ; elle ne saute jamais au premier point d'un ancien trajet.

## Limites assumées

Capteurs, balises et réseau simulés ; un seul occupant ; plan schématique ; pas d'authentification ; bus en mémoire.
Il s'agit d'un prototype pédagogique : un déploiement réel nécessiterait notamment des capteurs et une localisation
physiques, un broker persistant, une gestion multi-occupants et une intégration réelle avec les équipes de secours.
