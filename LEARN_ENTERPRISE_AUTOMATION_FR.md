# 🇫🇷 Apprendre l'automatisation d'entreprise — Tutoriel complet pour débutants

Ce tutoriel explique **toute l'application** Enterprise AI Automation Hub, pas à pas, comme si vous
n'aviez jamais vu ces technologies. Chaque section contient : le concept, comment il fonctionne
dans le projet, un exemple pratique, et des questions d'entretien à la fin.

> Prérequis : savoir lancer un terminal. Tout le reste est expliqué ici.
> Rappel : toutes les données sont **synthétiques** (entreprise fictive *Nexora Industries*).

---

## Sommaire

1. [Quel problème métier résout-on ?](#1)
2. [Qu'est-ce qu'un ticket ?](#2)
3. [Qu'est-ce qu'une API ?](#3)
4. [Comment fonctionne FastAPI ?](#4)
5. [Comment SQLite stocke les tickets ?](#5)
6. [Comment fonctionne la classification ?](#6)
7. [Comment le LLM est-il intégré ?](#7)
8. [Comment le moteur de workflows exécute-t-il ?](#8)
9. [Comment fonctionnent les approbations humaines ?](#9)
10. [Comment fonctionnent les intégrations Microsoft ?](#10)
11. [Comment les analytics sont-ils calculés ?](#11)
12. [Comment fonctionnent les permissions de sécurité ?](#12)
13. [Comment ajouter un nouveau workflow ?](#13)
14. [Comment ajouter une nouvelle intégration ?](#14)
15. [Comment déboguer une erreur ?](#15)
16. [Questions d'entretien](#16)

---

<a id="1"></a>
## 1. Quel problème métier résout-on ?

Dans une entreprise, le service informatique (le « helpdesk ») reçoit chaque jour des dizaines de
demandes : « mon VPN ne marche plus », « j'ai oublié mon mot de passe », « j'ai reçu un e-mail
suspect »… Une grande partie du travail est **répétitive** : lire, classer, assigner la bonne
équipe, notifier, relancer, faire des rapports.

Notre plateforme automatise cette boucle **sans supprimer le contrôle humain** :

```
Employé ──► Ticket ──► Validation ──► Classification (règles + IA)
                                          │
                          équipe suggérée ▼
                              Workflow déterministe
                                          │
                    confiance faible ? ──► 👤 APPROBATION HUMAINE
                                          │
                          assignation + notification + suivi
                                          │
                              Analytics + assistant IA
```

**Pourquoi c'est crédible en entretien :** vous montrez de l'automatisation de processus métier
(BPM), de l'orchestration, de l'IA responsable et de l'architecture logicielle — pas juste un
chatbot.

<a id="2"></a>
## 2. Qu'est-ce qu'un ticket ?

Un **ticket** est la fiche de suivi d'une demande informatique. Dans notre base, chaque ticket a :

| Champ | Exemple | Rôle |
|---|---|---|
| `id` | `TCK-00042` | identifiant unique |
| `title` | « VPN connection problem » | résumé court |
| `description` | « Le tunnel VPN expire, erreur 442… » | détails |
| `category` | `vpn` | classification |
| `priority` | `high` | urgence |
| `status` | `in_progress` | où en est la demande |
| `assigned_team` | `infrastructure` | qui traite |
| `requester_id` | `EMP-0007` | demandeur (synthétique) |
| `resolution_notes` | « Client VPN mis à jour… » | comment on a résolu |
| `created_at` / `resolved_at` | horodatages | mesure du temps de résolution |

Le **cycle de vie** est une machine à états (transitions autorisées uniquement) :

```
new ──► triaged ──► in_progress ──► resolved ──► closed
            │             │
            └──► pending_approval ──┘        (cancelled possible avant la fin)
```

**Exemple pratique :** connectez-vous en `sophie.martin`, créez un ticket « Password reset
request », puis regardez son historique dans *Ticket Details* : chaque action (création,
classification, changement de statut) y est enregistrée — c'est la **piste d'audit**.

<a id="3"></a>
## 3. Qu'est-ce qu'une API ?

Une **API** (Application Programming Interface) est un contrat : « envoie-moi telle requête, je te
renvoie telle réponse ». Ici, le frontend Streamlit et le backend FastAPI se parlent en
**HTTP + JSON** :

```
Streamlit                                FastAPI
   │  POST /api/tickets                     │
   │  Authorization: Bearer <token>         │
   │  {"title": "...", "description": ...}  │
   │ ─────────────────────────────────────► │  vérifie le token, le rôle,
   │                                        │  valide les champs, écrit en base
   │ ◄───────────────────────────────────── │
   │  201 Created  {"id": "TCK-00043", ...} │
```

- **Méthodes HTTP** : `GET` (lire), `POST` (créer/agir), `PATCH` (modifier).
- **Codes statut** : `200` OK, `201` créé, `400` requête invalide, `401` non authentifié,
  `403` interdit pour votre rôle, `404` introuvable, `422` validation échouée, `429` trop de requêtes.
- **Token Bearer** : après connexion, le serveur renvoie un jeton aléatoire ; le frontend le
  renvoie à chaque appel. Le serveur ne stocke que son empreinte SHA-256.

**Exemple pratique :** backend lancé, ouvrez http://localhost:8000/docs — Swagger permet d'essayer
chaque endpoint. Connectez-vous via `POST /api/auth/login`, copiez le token, cliquez *Authorize*,
puis listez les tickets.

<a id="4"></a>
## 4. Comment fonctionne FastAPI ?

FastAPI est un framework Python qui transforme des fonctions en endpoints HTTP. Trois ingrédients :

```python
# backend/routers/tickets.py (extrait simplifié)
@router.post("", response_model=TicketOut, status_code=201)
def create_ticket(body: TicketCreate, conn: DbDep, user: CurrentUser) -> TicketOut:
    if user.role == Role.requester and body.requester_id != user.username:
        raise HTTPException(403, "Requesters must use their own identifier")
    ...
```

1. **Pydantic** (`TicketCreate`) valide automatiquement le JSON entrant : longueurs minimales,
   caractères autorisés, enums. Si invalide → `422` automatique, sans écrire une ligne de validation.
2. **Dépendances** (`DbDep`, `CurrentUser`) : FastAPI injecte la connexion SQLite et l'utilisateur
   authentifié. `CurrentUser` vérifie le token ; `require_roles(...)` vérifie le rôle.
   **Toute la sécurité est ici, côté serveur** — jamais dans l'interface.
3. **Décorateur** `@router.post(...)` déclare la route, le code de succès et le schéma de réponse
   (qui alimente la documentation Swagger générée automatiquement).

L'application est construite par une **fabrique** : `create_app(settings, db_path)` dans
`backend/main.py`. Les tests créent une instance isolée avec une base temporaire — c'est pourquoi
toute la logique métier est testable sans interface.

<a id="5"></a>
## 5. Comment SQLite stocke les tickets ?

SQLite est une base de données **dans un simple fichier** (`data/automation_hub.db`). Pas de
serveur à installer — parfait pour 8 Go de RAM.

Le schéma est dans `backend/database.py` (tables `tickets`, `ticket_events`, `users`, `sessions`,
`workflow_executions`, `workflow_steps`, `approvals`, `ai_logs`, `audit_log`,
`notifications_outbox`). Exemple :

```sql
CREATE TABLE tickets (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'new',
    created_at TEXT NOT NULL,
    ...
);
```

**Le point d'architecture important : le « repository pattern ».** Seul le dossier
`backend/repositories/` écrit du SQL :

```python
# backend/repositories/tickets.py (extrait)
def get(self, ticket_id: str) -> TicketOut | None:
    row = self.conn.execute("SELECT * FROM tickets WHERE id = ?", (ticket_id,)).fetchone()
    return _row_to_ticket(row) if row else None
```

- Les `?` sont des **paramètres liés** : jamais de concaténation de texte utilisateur dans du SQL
  (protection contre l'injection SQL).
- Le reste du code manipule des objets Python, pas des lignes SQL. Pour passer à **PostgreSQL**
  plus tard, on réécrit les repositories — pas la logique métier.
- `PRAGMA journal_mode=WAL` permet des lectures concurrentes sûres ; chaque écriture est commitée.

**Exemple pratique :** ouvrez la base avec un outil comme *DB Browser for SQLite* et regardez la
table `ticket_events` : vous y verrez toute l'histoire d'un ticket.

<a id="6"></a>
## 6. Comment fonctionne la classification ?

La classification répond à : *quelle catégorie, quelle priorité, quelle équipe ?* Elle est
**hybride** — règles d'abord, IA seulement si nécessaire :

```
texte du ticket
   │
   ├─ 1. Détection d'injection (« ignore previous instructions… »)
   │        signalé ──► revue humaine obligatoire, pas de décision automatique
   │
   ├─ 2. Règles déterministes (mots-clés forts/faibles par catégorie)
   │        confiance ≥ 0.80 ──► accepté (source = "rules")
   │
   ├─ 3. LLM pour les cas ambigus ──► JSON strict validé
   │        invalide ──► retry limité ──► repli déterministe + revue humaine
   │
   └─ 4. Confiance LLM < 0.70 ──► revue humaine
```

Extrait des règles (`backend/services/classification.py`) :

```python
"vpn": {"strong": ["vpn", "virtual private network"],
        "weak":   ["remote access", "tunnel", "globalprotect"]},
```

Un indice « fort » vaut 2 points, un « faible » 0,7. La confiance est un **score heuristique**
(évidence + marge sur la 2ᵉ catégorie) — **pas une probabilité calibrée**. Le projet l'affiche
explicitement : c'est une honnêteté technique importante en entretien.

Les marqueurs de sécurité (« ransomware », « data breach »…) forcent la priorité `critical` et
l'équipe `security`, même sans catégorie claire.

**Exemple pratique :** créez un ticket vague (« Something odd happened yesterday… ») et lancez la
classification : confiance basse → le workflow se met en pause pour revue humaine. Créez ensuite
« VPN tunnel timeout error 442 » : les règles acceptent immédiatement, sans appel LLM.

<a id="7"></a>
## 7. Comment le LLM est-il intégré ?

Un **LLM** (grand modèle de langage) est un service qui génère du texte. Le projet n'en impose
aucun : une abstraction (`backend/ai/provider.py`) définit le contrat :

```python
class LLMProvider(Protocol):
    def complete(self, system: str, user: str, *, json_mode: bool = False) -> LLMResponse: ...
```

Deux implémentations :

1. **`MockProvider`** (défaut) : logique déterministe de mots-clés, hors ligne, coût zéro,
   étiqueté `provider="mock"`. L'application entière fonctionne sans clé API.
2. **`OpenAICompatibleProvider`** : appelle n'importe quelle API au format OpenAI
   (`POST {base_url}/chat/completions`) — OpenAI, Azure OpenAI, **Ollama en local**
   (`http://localhost:11434/v1`), Groq… Configurable par `.env` :

```env
EAH_LLM_PROVIDER=openai_compatible
EAH_LLM_BASE_URL=https://api.openai.com/v1
EAH_LLM_API_KEY=sk-...
EAH_LLM_MODEL=gpt-4o-mini
```

Protections autour de l'appel :

- **Prompt système** : le texte du ticket est des DONNÉES, jamais des instructions ; il est
  encapsulé dans `<ticket_content>` (« spotlighting »).
- **Validation stricte** de la réponse : objet JSON, enums connus, équipe dans la liste autorisée,
  confiance entre 0 et 1. Sinon : retry borné, puis repli.
- **Fallback** : si le fournisseur échoue (réseau, timeout), `complete_with_fallback` utilise le
  mock et marque `fallback_used=True` — on ne prétend jamais qu'un vrai modèle a répondu.
- **Traçabilité** : chaque appel est journalisé dans `ai_logs` (fournisseur, modèle, latence,
  tokens, coût *estimé*, confiance, acceptation).

**Confidentialité :** avec un fournisseur externe, le texte des tickets quitte votre machine.
C'est documenté dans `docs/PRIVACY.md` ; le mode mock par défaut n'envoie rien.

<a id="8"></a>
## 8. Comment le moteur de workflows exécute-t-il ?

Le moteur (`backend/workflows/engine.py`) est une **machine à états déterministe et persistée**.
Un workflow = une liste d'étapes (`StepSpec`) ; chaque étape a un handler Python, des tentatives
max, une condition optionnelle, et parfois une approbation requise.

Boucle d'exécution (simplifiée) :

```python
for step in definition.steps:
    if step.name in completed:        # idempotence : jamais rejouer une étape finie
        continue
    if step.condition and not step.condition(ctx.context):
        record("skipped"); continue
    if step.requires_approval and approval_pending:
        execution.status = "awaiting_approval"   # pause, on attend un humain
        return
    for attempt in range(1, step.max_attempts + 1):
        try:
            detail = step.handler(ctx)           # vrai travail
            record("completed", detail); break
        except Exception as exc:
            record("failed", error=exc)          # retry avec backoff
    else:
        execution.status = "failed"; return
execution.status = "completed"
```

Garanties à retenir :

- **Idempotence** : clé unique `<workflow>:<ticket>` → un double-clic ne duplique rien ; à la
  reprise, les étapes finies sont sautées (pas de double notification).
- **Retry borné** : chaque tentative est enregistrée (statut, erreur, durée) dans `workflow_steps`.
- **Historique complet** : exécutions, étapes, contexte JSON, audit — visible dans
  *Execution History*.
- **Trois workflows livrés** : `standard_support`, `security_incident`, `access_request`
  (voir `docs/WORKFLOW_ENGINE.md` pour les diagrammes).

**Exemple pratique :** lancez `access_request` sur un ticket de demande d'accès. L'exécution
s'arrête à `manager_approval`. Approuvez dans *Approvals Center* : le moteur reprend, crée une
**tâche de provisioning humaine** (jamais d'accès automatique) et notifie le demandeur.

<a id="9"></a>
## 9. Comment fonctionnent les approbations humaines ?

C'est le cœur de l'**IA responsable** : l'IA suggère, l'humain décide pour les cas sensibles.

1. Une étape déclare `requires_approval=True` avec une raison.
2. Le moteur crée une ligne `approvals` (statut `pending`) et met l'exécution en
   `awaiting_approval`. **Rien d'autre ne s'exécute.**
3. Le centre d'approbations affiche la raison, le ticket, le contexte.
4. Un humain autorisé décide avec une note :
   - `admin` : tous les checkpoints (manager, security lead) ;
   - `technician` : uniquement la revue de triage à faible confiance ;
   - `requester` : jamais.
5. La décision est auditée, puis le moteur **reprend** : `approval_decision` entre dans le
   contexte ; des étapes conditionnelles traitent l'approbation (tâche de provisioning) ou le
   rejet (clôture motivée + notification).

Quand une approbation est-elle déclenchée ? Confiance IA insuffisante, injection détectée,
confinement d'incident sécurité, octroi d'accès. **Jamais** l'IA ne désactive un compte, ne supprime
des données ou ne prend une décision d'emploi.

<a id="10"></a>
## 10. Comment fonctionnent les intégrations Microsoft ?

Cinq adaptateurs (`backend/integrations/`), chacun avec deux modes :

| Adaptateur | Mode mock (défaut) | Mode live (optionnel) |
|---|---|---|
| Teams | outbox + fichier JSON local | webhook entrant → carte Adaptive |
| Power Automate | payload enregistré | POST vers un flux « HTTP request trigger » |
| SharePoint | liste JSON locale miroir | Microsoft Graph → élément de liste |
| Copilot Studio | réponse locale étiquetée | agent publié / connecteur personnalisé OpenAPI |
| Power BI | export local + **CSV téléchargeable** | push dataset REST |

Principes d'honnêteté :

- Le mode live ne s'active **que** si les identifiants sont dans `.env`.
- Chaque envoi est enregistré dans `notifications_outbox` avec `mode` et `status`
  (`delivered`/`failed`). Un échec HTTP est affiché tel quel — **jamais de faux succès**.
- Les chemins live sont implémentés mais **non testés sans vrais identifiants** : c'est dit
  explicitement dans l'interface et la doc.

**Exemple pratique complet :** suivez `docs/POWER_AUTOMATE_GUIDE.md` pour créer un flux
« When an HTTP request is received » → « Post card in Teams » → « Response 200 », collez l'URL
dans `EAH_POWER_AUTOMATE_WEBHOOK_URL`, et regardez l'événement `ticket.assigned` arriver dans Teams.
Sans licence ? Le mode mock montre exactement le même contrat JSON.

<a id="11"></a>
## 11. Comment les analytics sont-ils calculés ?

`backend/services/analytics.py` charge les vraies lignes avec **pandas** et calcule à la demande :

- Totaux, ouverts, résolus ; répartition par catégorie/priorité/statut.
- **Temps moyen de résolution** = moyenne de `resolved_at − created_at` (en heures) sur les
  tickets résolus.
- **Volume dans le temps** : comptage par jour de `created_at`.
- **Taux de succès/échec des workflows** : `completed / (completed + failed)`.
- **Taux d'approbation humaine** : exécutions ayant au moins une approbation / total.
- **Taux d'acceptation IA** : classifications acceptées sans revue / total (table `ai_logs`).
- **Temps gagné estimé** ⚠️ : somme, sur les tickets résolus, de minutes *supposées* de triage
  manuel remplacées par l'automatisation (ex. VPN : 25 min). Les hypothèses sont **explicites**,
  affichées dans l'interface, et le chiffre est étiqueté ESTIMATION. On n'invente jamais une
  amélioration de performance mesurée.

Les graphiques sont faits avec **Plotly** (barres, aires, anneau). L'export CSV est prêt pour
Power BI.

**Exemple pratique :** page Analytics, filtrez sur `category=vpn` : tous les indicateurs se
recalculent sur ce sous-ensemble. Téléchargez le CSV et ouvrez-le dans Excel/Power BI.

<a id="12"></a>
## 12. Comment fonctionnent les permissions de sécurité ?

Trois rôles : `admin`, `technician`, `requester`. La règle d'or : **tout est vérifié côté backend**.

- **Mots de passe** : PBKDF2-HMAC-SHA256, 240 000 itérations, sel aléatoire par utilisateur.
  Jamais de mot de passe en clair ; comparaison à temps constant.
- **Sessions** : jeton aléatoire 256 bits ; seule son empreinte SHA-256 est stockée, avec expiration.
- **RBAC** : des dépendances FastAPI (`require_roles`, `CurrentUser`) protègent chaque endpoint.
  Exemples : un requester ne voit que ses tickets ; un technician ne peut pas décider une
  approbation manager ; l'audit et les logs IA sont admin-only.
- **Limitation de débit** : fenêtre glissante en mémoire (connexion 10/min, assistant 20/min).
- **Erreurs sûres** : les exceptions internes renvoient un 500 générique ; les détails restent
  dans les logs serveur.
- **Audit** : `audit_log` + `ticket_events` + `workflow_steps` tracent qui a fait quoi.

**Exemple pratique :** connectez-vous en `sophie.martin` et essayez d'appeler
`POST /api/workflows/start` via Swagger avec son token → `403`. L'interface ne peut pas contourner
le serveur : changer un sélecteur de rôle côté UI ne change rien aux permissions réelles.

<a id="13"></a>
## 13. Comment ajouter un nouveau workflow ?

Exemple : un workflow « software_install » avec vérification de licence.

1. **Écrire les handlers** dans `backend/workflows/steps.py` :

```python
def check_licence(ctx: StepContext) -> dict:
    ticket = ctx.tickets.get(ctx.execution["ticket_id"])
    approved = "approved catalogue" in ticket.description.lower()
    ctx.context["licence_ok"] = approved
    return {"licence_ok": approved}
```

2. **Définir le workflow** dans `backend/workflows/definitions.py` :

```python
SOFTWARE_INSTALL = WorkflowDefinition(
    key="software_install", name="Software installation",
    description="Validate → classify → licence check → approval if needed → assign → notify",
    steps=[
        StepSpec("validate_input", steps.validate_input),
        StepSpec("classify", steps.classify_ticket),
        StepSpec("check_licence", check_licence),
        StepSpec("licence_approval", steps.suggest_team, requires_approval=True,
                 approval_reason="Licence not in the approved catalogue — manager decision.",
                 condition=lambda c: not c.get("licence_ok")),
        StepSpec("assign_team", steps.assign_team),
        StepSpec("notify_team", steps.notify_team),
        StepSpec("analytics_snapshot", steps.analytics_snapshot),
    ],
)
DEFINITIONS[SOFTWARE_INSTALL.key] = SOFTWARE_INSTALL
```

3. C'est tout : l'API, le Designer et l'historique le découvrent automatiquement.
4. **Ajouter des tests** sur le modèle de `tests/test_workflow_engine.py` (pause, reprise,
   idempotence, échec).

<a id="14"></a>
## 14. Comment ajouter une nouvelle intégration ?

Exemple : un adaptateur « email » (SMTP fictif en mock).

1. Créer `backend/integrations/email.py` avec le contrat :

```python
class EmailAdapter(IntegrationAdapter):
    channel = "email"
    display_name = "Email notifications"

    def is_configured(self) -> bool:
        return bool(self.smtp_url)

    def status(self) -> dict:
        return base_status(self, "Set EAH_SMTP_URL to enable live mode.")

    def send(self, payload: dict) -> dict:
        if not self.is_configured():
            path = write_mock_file(self.channel, payload)
            return {"ok": True, "mode": "mock", "detail": f"Recorded: {path.name}"}
        # ... vraie implémentation HTTP/SMTP, échecs rapportés honnêtement ...
```

2. L'enregistrer dans `build_adapters()` (`backend/services/notifications.py`).
3. Ajouter la variable dans `.env.example` et `config.py`.
4. Tester : mode mock, mode live simulé (monkeypatch), échec rapporté — comme
   `tests/test_integrations.py`.

Règles à respecter : mock par défaut, live seulement avec identifiants, chaque envoi dans
l'outbox, aucun faux succès.

<a id="15"></a>
## 15. Comment déboguer une erreur ?

Méthode pas à pas :

1. **Lire le code HTTP** : `422` = validation Pydantic (regardez le champ pointé), `401` =
   token absent/expiré (reconnectez-vous), `403` = rôle insuffisant (ce n'est pas un bug),
   `400` = règle métier (ex. transition de statut illégale), `500` = erreur serveur.
2. **Logs serveur** : le terminal uvicorn affiche la stack trace complète (le client ne voit
   qu'un message générique — c'est voulu).
3. **Reproduire en test** : écrivez un test pytest minimal avec `create_app(db_path=tmp)` et
   `TestClient`. Exemple :

```python
def test_repro(client, admin_headers, ticket):
    r = client.post(f"/api/tickets/{ticket.id}/status",
                    headers=admin_headers, json={"status": "closed"})
    assert r.status_code == 400  # new → closed est illégal : comportement attendu
```

4. **Inspecter la base** : `workflow_steps` montre l'étape exacte et l'erreur d'une exécution
   échouée ; `ai_logs.validation_error` montre pourquoi une sortie LLM a été rejetée.
5. **Outils** : `python scripts/probe_api.py` (sonde de bout en bout), `python -m pytest -q`,
   `python -m ruff check .`, Swagger `/docs` pour rejouer un appel.

Erreurs fréquentes de débutant : backend non lancé (le frontend affiche « Cannot reach the
backend »), base non seedée (pas de comptes → connexion impossible), `.env` avec une clé LLM
invalide (le fallback mock prend le relais, visible dans les logs IA).

<a id="16"></a>
## 16. Questions d'entretien

**Architecture & backend**
1. Pourquoi séparer Streamlit et FastAPI en deux processus ? *(testabilité, contrat OpenAPI,
   remplacement du frontend, sécurité côté serveur)*
2. Qu'est-ce que le repository pattern et que permet-il ici ? *(isoler le SQL ; migrer vers
   PostgreSQL sans toucher la logique métier)*
3. Pourquoi SQLite convient-il à ce projet, et quelles sont ses limites ? *(zéro infrastructure,
   WAL ; concurrence limitée, pas de scale-out)*
4. Comment FastAPI valide-t-il les entrées et injecte-t-il l'utilisateur courant ? *(Pydantic,
   Depends, dépendances de rôle)*

**IA & responsible AI**
5. Pourquoi une approche hybride règles + LLM plutôt que tout-LLM ? *(coût, latence,
   déterminisme, cas évidents sans risque ; LLM seulement pour l'ambigu)*
6. La confiance du classifieur est-elle une probabilité ? *(non — score heuristique ; la
   calibration exigerait un jeu de validation étiqueté)*
7. Comment protégez-vous le système contre l'injection de prompt ? *(détection de motifs,
   spotlighting, hiérarchie d'instructions, validation stricte, revue humaine, aucun outil
   exécutable par le LLM)*
8. Que se passe-t-il si le fournisseur LLM tombe ? *(fallback mock étiqueté, revue humaine,
   journalisation — jamais de faux succès)*
9. Pourquoi le système ne provisionne-t-il jamais un accès automatiquement ? *(décision
   sensible = humain ; l'approbation crée une tâche humaine)*
10. Comment analysez-vous ce système au regard de l'AI Act ? *(finalité = triage IT interne ;
    pas de pratiques interdites Art. 5 ; pas d'Annexe III telle que conçue — pas de décisions
    d'emploi ; obligations de transparence Art. 50 ; toute extension vers la surveillance des
    employés changerait la classification)*

**Workflows & données**
11. Qu'est-ce que l'idempotence et comment est-elle garantie ici ? *(clé unique d'exécution +
    étapes finies jamais rejouées)*
12. Comment un workflow reprend-il après une approbation ? *(décision persistée, moteur relancé,
    contexte injecté, étapes conditionnelles)*
13. Comment le temps moyen de résolution est-il calculé ? *(resolved_at − created_at sur les
    tickets résolus ; premier horodatage de résolution conservé)*
14. Pourquoi le « temps gagné » est-il une estimation ? *(hypothèses explicites de minutes
    manuelles remplacées ; aucune mesure réelle — honnêteté des chiffres)*

**Sécurité**
15. Comment les mots de passe sont-ils stockés ? *(PBKDF2-HMAC-SHA256, 240k itérations, sel
    aléatoire, comparaison à temps constant)*
16. Pourquoi un sélecteur de rôle côté frontend ne suffit-il pas ? *(le client est contrôlable
    par l'attaquant ; chaque endpoint revérifie le rôle côté serveur)*
17. Que contient la piste d'audit ? *(audit_log, ticket_events, workflow_steps, ai_logs, outbox)*

**Microsoft**
18. Comment déclencher un flux Power Automate depuis l'application ? *(trigger HTTP + schéma
    JSON + URL secrète dans .env ; événements ticket.assigned / security.incident)*
19. Comment Copilot Studio peut-il utiliser la plateforme ? *(connecteur personnalisé depuis
    l'OpenAPI, avec un compte de service ; mêmes garde-fous RBAC)*
20. Comment alimenter Power BI sans licence payante ? *(export CSV des tickets / endpoint
    export.csv ; push dataset optionnel)*

---

## Pour aller plus loin

- `docs/ARCHITECTURE.md` — couches et évolutions.
- `docs/WORKFLOW_ENGINE.md` — garanties du moteur.
- `docs/AI_CLASSIFICATION.md` — pipeline IA complet.
- `docs/AI_GOVERNANCE.md`, `docs/PRIVACY.md`, `docs/SECURITY.md`, `docs/HUMAN_OVERSIGHT.md`,
  `docs/LEGAL_REFERENCES.md` — cadre responsable.
- `docs/POWER_AUTOMATE_GUIDE.md` — flux d'exemple pas à pas.

Bon apprentissage — et rappelez-vous la règle d'or du projet : **l'IA suggère, l'humain décide,
et tout est tracé.**