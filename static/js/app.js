// app.js — interactions transverses de l'interface (vanilla JS, aucune dépendance).
// Chaque bloc s'active seulement si les éléments concernés existent sur la page courante.

// ---------------------------------------------------------------------------
// 1) Sidebar mobile : tiroir coulissant piloté par le bouton burger
// ---------------------------------------------------------------------------
(function initSidebar() {
    const sidebar = document.getElementById('sidebar');
    const burger = document.getElementById('burger');
    const overlay = document.getElementById('sidebar-overlay');
    if (!sidebar || !burger || !overlay) return;   // pages sans sidebar (login/register)

    function ouvrir() {
        sidebar.classList.add('ouverte');
        overlay.classList.add('visible');
        document.body.style.overflow = 'hidden';   // empêche la page de défiler derrière le tiroir
    }
    function fermer() {
        sidebar.classList.remove('ouverte');
        overlay.classList.remove('visible');
        document.body.style.overflow = '';
    }

    burger.addEventListener('click', ouvrir);
    overlay.addEventListener('click', fermer);
    // Échap ferme le tiroir : raccourci attendu pour tout panneau superposé
    document.addEventListener('keydown', (e) => { if (e.key === 'Escape') fermer(); });
    // un clic sur un lien de navigation referme le tiroir, sinon il resterait ouvert sur la page suivante
    sidebar.querySelectorAll('.nav-link').forEach((lien) => lien.addEventListener('click', fermer));
})();

// ---------------------------------------------------------------------------
// 2) Zones de dépôt de fichier : aperçu immédiat + glisser-déposer
// ---------------------------------------------------------------------------
(function initFileDrop() {
    document.querySelectorAll('.file-drop').forEach((zone) => {
        const input = zone.querySelector('input[type="file"]');
        const apercu = zone.querySelector('.preview-area');
        if (!input) return;

        function afficherApercu(fichier) {
            if (!apercu || !fichier || !fichier.type.startsWith('image/')) return;
            const lecteur = new FileReader();   // convertit le fichier local en data-URL, sans envoi au serveur
            lecteur.onload = () => { apercu.innerHTML = '<img src="' + lecteur.result + '" alt="aperçu" />'; };
            lecteur.readAsDataURL(fichier);
        }

        // message d'erreur affiché dans la zone de dépôt elle-même, plutôt qu'en alert() bloquante
        function afficherErreurZone(zoneCible, message) {
            let bloc = zoneCible.querySelector('.erreur-fichier');
            if (!bloc) {
                bloc = document.createElement('div');
                bloc.className = 'erreur-fichier';
                bloc.style.cssText = 'color:#fda4af;font-size:.8rem;margin-top:.5rem;font-weight:600';
                zoneCible.appendChild(bloc);
            }
            bloc.textContent = message;
            if (apercu) apercu.innerHTML = '';   // un aperçu périmé ne doit pas rester à côté d'une erreur
        }

        function effacerErreurZone(zoneCible) {
            const bloc = zoneCible.querySelector('.erreur-fichier');
            if (bloc) bloc.remove();
        }

        // contrôle immédiat côté client : évite un aller-retour serveur pour une erreur évidente.
        // Le serveur revalide de toute façon (MAX_CONTENT_LENGTH + extension + type MIME) : ceci n'est
        // qu'un confort d'utilisation, jamais une garantie de sécurité.
        const TAILLE_MAX = 10 * 1024 * 1024;                 // 10 Mo, aligné sur MAX_CONTENT_LENGTH côté Flask
        const EXTENSIONS = ['png', 'jpg', 'jpeg'];

        function fichierValide(fichier) {
            const extension = fichier.name.split('.').pop().toLowerCase();
            if (!EXTENSIONS.includes(extension)) {
                afficherErreurZone(zone, 'Format non autorisé — PNG, JPG ou JPEG uniquement.');
                return false;
            }
            if (fichier.size > TAILLE_MAX) {
                afficherErreurZone(zone, 'Fichier trop volumineux — 10 Mo maximum.');
                return false;
            }
            return true;
        }

        // affiche le nom du fichier retenu, puisque le libellé natif « No file chosen » est masqué
        const nomFichier = zone.querySelector('.nom-fichier');
        function afficherNom(fichier) {
            if (!nomFichier) return;
            nomFichier.textContent = fichier ? fichier.name : 'Aucun fichier sélectionné';
            nomFichier.classList.toggle('rempli', !!fichier);
        }

        input.addEventListener('change', () => {
            const fichier = input.files[0];
            if (!fichier) { afficherNom(null); return; }
            if (!fichierValide(fichier)) { input.value = ''; afficherNom(null); return; }  // rien d'invalide ne part au serveur
            effacerErreurZone(zone);
            afficherNom(fichier);
            afficherApercu(fichier);
        });

        // le navigateur ouvrirait le fichier dans l'onglet si on ne bloquait pas ces événements
        ['dragenter', 'dragover'].forEach((evt) => zone.addEventListener(evt, (e) => {
            e.preventDefault();
            zone.classList.add('dragging');
        }));
        ['dragleave', 'drop'].forEach((evt) => zone.addEventListener(evt, (e) => {
            e.preventDefault();
            zone.classList.remove('dragging');
        }));

        zone.addEventListener('drop', (e) => {
            const fichier = e.dataTransfer.files[0];
            if (!fichier) return;
            if (!fichierValide(fichier)) return;   // même contrôle que par le sélecteur de fichier
            // DataTransfer est le seul moyen d'injecter un fichier déposé dans un <input type=file>
            const dt = new DataTransfer();
            dt.items.add(fichier);
            input.files = dt.files;
            effacerErreurZone(zone);
            afficherNom(fichier);
            afficherApercu(fichier);
        });
    });
})();

// ---------------------------------------------------------------------------
// 3) Soumission en arrière-plan (sans rechargement de page)
//    Un formulaire marqué data-ajax est envoyé par fetch ; le serveur répond { ok, html }.
//    - ok  : le formulaire est remplacé par le résultat (ex. écran de téléchargement)
//    - !ok : le fragment est affiché dans la zone de message, le formulaire reste en place
//    Sans JavaScript, le formulaire retombe sur un POST classique : rien n'est perdu.
// ---------------------------------------------------------------------------
(function initFormulairesAjax() {
    document.querySelectorAll('form[data-ajax]').forEach((formulaire) => {
        const cible = document.querySelector(formulaire.dataset.cible);      // conteneur remplacé en cas de succès
        const zoneMessage = document.querySelector(formulaire.dataset.message); // zone d'affichage du fragment
        const bouton = formulaire.querySelector('[type="submit"]');

        formulaire.addEventListener('submit', async (evenement) => {
            evenement.preventDefault();   // c'est ce qui empêche le rechargement de la page

            const libelleInitial = bouton ? bouton.value || bouton.textContent : '';
            if (bouton) {
                bouton.disabled = true;   // évite une double soumission pendant le traitement
                if (bouton.tagName === 'INPUT') bouton.value = 'Traitement en cours…';
                else bouton.textContent = 'Traitement en cours…';
            }
            if (zoneMessage) zoneMessage.innerHTML = '';

            try {
                const reponse = await fetch(formulaire.action || window.location.pathname, {
                    method: 'POST',
                    body: new FormData(formulaire),
                    // en-tête reconnu côté Flask (_est_requete_ajax) pour renvoyer un fragment plutôt qu'une page
                    headers: { 'X-Requested-With': 'fetch' },
                });
                const data = await reponse.json();

                if (data.ok && cible) {
                    cible.innerHTML = data.html;
                    cible.scrollIntoView({ behavior: 'smooth', block: 'start' });
                } else if (zoneMessage) {
                    zoneMessage.innerHTML = data.html;
                }
                // les fragments injectés contiennent des boutons "copier" : il faut les réactiver
                brancherBoutonsCopier();
            } catch (erreur) {
                if (zoneMessage) {
                    zoneMessage.innerHTML = '<div class="alerte alerte-danger"><span>'
                        + 'Le serveur n\'a pas répondu. Vérifiez votre connexion et réessayez.</span></div>';
                }
            } finally {
                if (bouton) {
                    bouton.disabled = false;
                    if (bouton.tagName === 'INPUT') bouton.value = libelleInitial;
                    else bouton.textContent = libelleInitial;
                }
            }
        });
    });
})();

// ---------------------------------------------------------------------------
// 4) Boutons "copier" : data-copier="#selecteur"
// ---------------------------------------------------------------------------
// fonction nommée (et non IIFE) : elle est rappelée après chaque injection de fragment AJAX,
// car les boutons "copier" arrivant du serveur n'existaient pas au chargement de la page
function brancherBoutonsCopier() {
    document.querySelectorAll('[data-copier]').forEach((bouton) => {
        if (bouton.dataset.copierBranche) return;   // garde-fou : ne jamais lier deux fois le même bouton
        bouton.dataset.copierBranche = '1';
        bouton.addEventListener('click', () => {
            const cible = document.querySelector(bouton.dataset.copier);
            if (!cible) return;
            navigator.clipboard.writeText(cible.textContent.trim()).then(() => {
                const libelle = bouton.textContent;
                bouton.textContent = 'Copié !';
                setTimeout(() => { bouton.textContent = libelle; }, 1500);  // retour au libellé initial
            });
        });
    });
}
brancherBoutonsCopier();

// ---------------------------------------------------------------------------
// 4) Modales : data-modale-ouvrir="id" / data-modale-fermer="id"
// ---------------------------------------------------------------------------
(function initModales() {
    document.querySelectorAll('[data-modale-ouvrir]').forEach((b) => {
        b.addEventListener('click', () => {
            const m = document.getElementById(b.dataset.modaleOuvrir);
            if (m) m.hidden = false;
        });
    });
    document.querySelectorAll('[data-modale-fermer]').forEach((b) => {
        b.addEventListener('click', () => {
            const m = document.getElementById(b.dataset.modaleFermer);
            if (m) m.hidden = true;
        });
    });
    // clic sur le fond (et non sur la carte) = fermeture, comportement attendu d'une modale
    document.querySelectorAll('.modale-fond').forEach((fond) => {
        fond.addEventListener('click', (e) => { if (e.target === fond) fond.hidden = true; });
    });
})();

// ---------------------------------------------------------------------------
// 5) Carousel de la page d'accueil : flèches + points de position
// ---------------------------------------------------------------------------
(function initCarousel() {
    const carousel = document.querySelector('.carousel');
    if (!carousel) return;

    const piste = carousel.querySelector('.carousel-piste');
    const items = carousel.querySelectorAll('.carousel-item');
    const points = carousel.querySelectorAll('.carousel-point');
    const precedent = carousel.querySelector('[data-carousel="precedent"]');
    const suivant = carousel.querySelector('[data-carousel="suivant"]');
    if (!piste || items.length === 0) return;

    function largeurPas() {
        // largeur d'une carte + l'espace qui la suit : garantit un défilement carte par carte
        const style = getComputedStyle(piste);
        return items[0].getBoundingClientRect().width + parseFloat(style.gap || 0);
    }

    if (precedent) precedent.addEventListener('click', () => piste.scrollBy({ left: -largeurPas() }));
    if (suivant) suivant.addEventListener('click', () => piste.scrollBy({ left: largeurPas() }));

    points.forEach((point, i) => {
        point.addEventListener('click', () => piste.scrollTo({ left: largeurPas() * i }));
    });

    // synchronise les points avec la position réelle, y compris après un glissement au doigt
    piste.addEventListener('scroll', () => {
        const index = Math.round(piste.scrollLeft / largeurPas());
        points.forEach((p, i) => p.classList.toggle('actif', i === index));
    });
})();

// ---------------------------------------------------------------------------
// 6) Raccourcis de facteurs N (page de comparaison)
//    Remplissent le champ d'un clic, sans interdire la saisie libre.
// ---------------------------------------------------------------------------
(function initRaccourcisFacteurs() {
    const champ = document.querySelector('input[name="facteurs"]');
    if (!champ) return;
    document.querySelectorAll('[data-facteurs]').forEach((bouton) => {
        bouton.addEventListener('click', () => {
            champ.value = bouton.dataset.facteurs;
            champ.focus();   // l'utilisateur voit où la valeur a atterri et peut l'ajuster
        });
    });
})();

// ---------------------------------------------------------------------------
// 7) Indicateur de force du mot de passe (page d'inscription)
// ---------------------------------------------------------------------------
(function initForceMotDePasse() {
    const champ = document.querySelector('input[name="password"]');
    const jauge = document.getElementById('force-jauge');
    const texte = document.getElementById('force-texte');
    if (!champ || !jauge || !texte) return;   // seulement présent sur la page d'inscription

    const niveaux = [
        { label: 'Très faible', couleur: '#fb7185' },
        { label: 'Faible', couleur: '#fbbf24' },
        { label: 'Moyen', couleur: '#fbbf24' },
        { label: 'Bon', couleur: '#34d399' },
        { label: 'Excellent', couleur: '#34d399' },
    ];

    champ.addEventListener('input', () => {
        const v = champ.value;
        // score simple et lisible : longueur + variété de caractères
        let score = 0;
        if (v.length >= 6) score++;
        if (v.length >= 10) score++;
        if (/[A-Z]/.test(v) && /[a-z]/.test(v)) score++;
        if (/\d/.test(v)) score++;
        if (/[^A-Za-z0-9]/.test(v)) score++;

        if (v.length === 0) {
            jauge.style.width = '0%';
            texte.textContent = '';
            return;
        }
        const niveau = niveaux[Math.min(score, niveaux.length) - 1] || niveaux[0];
        jauge.style.width = (score / 5) * 100 + '%';
        jauge.style.background = niveau.couleur;
        texte.textContent = niveau.label;
        texte.style.color = niveau.couleur;
    });
})();
