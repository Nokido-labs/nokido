// Nokido — page Clients OAuth, lot B (interface HTML/JS seule).
// Vanilla, aucun script en ligne dans le HTML, aucune donnée serveur par innerHTML/outerHTML/insertAdjacentHTML/eval/Function.
// Toute donnée serveur est insersee par textContent / createElement / setAttribute.
// L'API est consommee par une SEULE fonction api(methode, corps) pour s'adapter au lot A en un seul endroit.

(function () {
  'use strict';

  // ── Sélecteurs DOM ──────────────────────────────────────────────────────
  var elBandeau = document.getElementById('bandeau-accord');
  var elFiltreOrigine = document.getElementById('filtre-origine');
  var elFiltreEtat = document.getElementById('filtre-etat');
  var elBtnRafraichir = document.getElementById('btn-rafraichir');
  var elCorpsTableau = document.getElementById('corps-tableau');
  var elMessageVide = document.getElementById('message-vide');
  var elCompteSelection = document.getElementById('compte-selection');
  var elBtnRevoquerSelection = document.getElementById('btn-revoquer-selection');
  var elSelectAll = document.getElementById('select-all');
  var elFormInscription = document.getElementById('form-inscription');
  var elFormPerimetre = document.getElementById('form-perimetre');
  var elFormulairePerimetre = document.getElementById('formulaire-perimetre');
  var elBtnAnnulerPerimetre = document.getElementById('btn-annuler-perimetre');
  var elDialogRevocation = document.getElementById('dialog-revocation');
  var elBtnAnnulerRevocation = document.getElementById('btn-annuler-revocation');
  var elResumeRevocation = document.getElementById('revocation-resume');
  var elZoneMessage = document.getElementById('zone-message');

  // ── État ────────────────────────────────────────────────────────────────
  var clients = [];          // liste brute des clients (données serveur)
  var selection = new Set(); // client_id sélectionnés

  // ── API unique (lot A) ─────────────────────────────────────────────────
  function api(methode, corps) {
    var init = {
      method: methode,
      headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
      credentials: 'same-origin'
    };
    if (corps !== undefined && corps !== null) {
      init.body = JSON.stringify(corps);
    }
    return fetch('/admin/clients', init).then(function (reponse) {
      if (!reponse.ok) {
        return reponse.json().then(function (erreurJson) {
          var err = new Error(erreurJson && erreurJson.error ? erreurJson.error : 'Erreur HTTP ' + reponse.status);
          err.status = reponse.status;
          err.errorJson = erreurJson;
          throw err;
        });
      }
      if (reponse.status === 204) return null;
      return reponse.json();
    });
  }

  // ── Utilitaires DOM sûrs (textContent / createElement / setAttribute) ──
  function creerCellule(texte) {
    var td = document.createElement('td');
    td.textContent = texte === null || texte === undefined ? '' : String(texte);
    return td;
  }

  function creerBadge(texte, classe) {
    var span = document.createElement('span');
    span.className = 'badge ' + classe;
    span.textContent = texte;
    return span;
  }

  function creerLien(texte, href) {
    var a = document.createElement('a');
    a.href = href;
    a.textContent = texte;
    return a;
  }

  function formaterDerniereEmission(valeur) {
    // null -> "INCONNU", jamais "jamais"
    if (valeur === null || valeur === undefined) return 'INCONNU';
    return String(valeur);
  }

  function classeEtat(etat) {
    if (etat === 'actif') return 'etat-actif';
    if (etat === 'revoque') return 'etat-revoque';
    if (etat === 'expire') return 'etat-expire';
    // INCONNU et tout autre : pas de vert, badge neutre
    return 'etat-inconnu';
  }

  function afficherMessage(texte, type) {
    elZoneMessage.textContent = '';
    if (!texte) return;
    var div = document.createElement('div');
    div.className = 'msg msg-' + (type || 'info');
    div.setAttribute('role', 'status');
    div.textContent = texte;
    elZoneMessage.appendChild(div);
  }

  function afficherBandeauAccord(afficher) {
    if (afficher) {
      elBandeau.removeAttribute('hidden');
      elBandeau.setAttribute('aria-hidden', 'false');
    } else {
      elBandeau.setAttribute('hidden', '');
      elBandeau.setAttribute('aria-hidden', 'true');
    }
  }

  // ── Rendu du tableau ────────────────────────────────────────────────────
  function filtrerEtTrier(liste) {
    var origine = elFiltreOrigine.value;
    var etat = elFiltreEtat.value;
    return liste.filter(function (c) {
      var okOrigine = !origine || c.origine === origine;
      var okEtat = !etat || c.etat === etat;
      return okOrigine && okEtat;
    }).sort(function (a, b) {
      var ia = a.client_id ? String(a.client_id).localeCompare(b.client_id || '') : 0;
      return ia;
    });
  }

  function remplirCheckboxSelection(checkbox, clientId) {
    checkbox.checked = selection.has(clientId);
  }

  function renduTableau() {
    var affiches = filtrerEtTrier(clients);
    elCorpsTableau.textContent = '';

    if (affiches.length === 0) {
      elMessageVide.removeAttribute('hidden');
      elBtnRevoquerSelection.disabled = true;
      elCompteSelection.textContent = '0 sélectionné';
      elSelectAll.checked = false;
      elSelectAll.disabled = true;
      return;
    }
    elMessageVide.setAttribute('hidden', '');
    elSelectAll.disabled = false;
    elSelectAll.checked = selection.size === clients.length && clients.length > 0;

    affiches.forEach(function (client) {
      var tr = document.createElement('tr');
      tr.setAttribute('data-cid', String(client.client_id || ''));

      // Case de sélection
      var tdCheck = document.createElement('td');
      var cb = document.createElement('input');
      cb.type = 'checkbox';
      cb.setAttribute('aria-label', 'Sélectionner ' + String(client.client_id || ''));
      remplirCheckboxSelection(cb, client.client_id);
      cb.addEventListener('change', function () {
        if (cb.checked) selection.add(client.client_id);
        else selection.delete(client.client_id);
        miseAJourSelection();
      });
      tdCheck.appendChild(cb);
      tr.appendChild(tdCheck);

      // Client ID
      tr.appendChild(creerCellule(client.client_id));
      // Nom (donnée serveur -> textContent uniquement)
      tr.appendChild(creerCellule(client.client_name));
      // Origine
      tr.appendChild(creerCellule(client.origine));
      // État (INCONNU affiché tel quel, jamais en vert)
      var tdEtat = document.createElement('td');
      tdEtat.appendChild(creerBadge(client.etat, classeEtat(client.etat)));
      tr.appendChild(tdEtat);
      // Dernière émission : null -> "INCONNU", jamais "jamais"
      tr.appendChild(creerCellule(formaterDerniereEmission(client.derniere_emission)));
      // Redirections
      var uris = Array.isArray(client.redirect_uris) ? client.redirect_uris : [];
      tr.appendChild(creerCellule(uris.length ? uris.join(', ') : '—'));
      // Périmètre (ring + outils)
      var perim = client.perimetre || {};
      var outils = Array.isArray(perim.outils) ? perim.outils : [];
      var perimTexte = 'ring ' + (perim.ring !== undefined ? perim.ring : '—')
        + (outils.length ? ' · ' + outils.join(', ') : '');
      tr.appendChild(creerCellule(perimTexte));

      // Actions (éditer périmètre + révoquer unitaire)
      var tdAction = document.createElement('td');
      var btnEditer = document.createElement('button');
      btnEditer.type = 'button';
      btnEditer.className = 'btn btn-secondaire btn-petit';
      btnEditer.textContent = 'Périmètre';
      btnEditer.addEventListener('click', function () { ouvrirEditionPerimetre(client); });
      var btnRevoquer = document.createElement('button');
      btnRevoquer.type = 'button';
      btnRevoquer.className = 'btn btn-danger btn-petit';
      btnRevoquer.textContent = 'Révoquer';
      btnRevoquer.addEventListener('click', function () { demanderRevocation([client.client_id], client.client_name); });
      tdAction.appendChild(btnEditer);
      tdAction.appendChild(btnRevoquer);
      tr.appendChild(tdAction);

      elCorpsTableau.appendChild(tr);
    });

    miseAJourSelection();
  }

  function miseAJourSelection() {
    elCompteSelection.textContent = selection.size + ' sélectionné' + (selection.size > 1 ? 's' : '');
    elBtnRevoquerSelection.disabled = selection.size === 0;
    elSelectAll.checked = selection.size === clients.length && clients.length > 0;
  }

  // ── Chargement de la liste ─────────────────────────────────────────────
  function chargerListe() {
    api('GET').then(function (donnees) {
      if (donnees && Array.isArray(donnees.clients)) {
        clients = donnees.clients;
      } else {
        clients = [];
      }
      renduTableau();
      afficherMessage('Liste des clients rechargee (' + clients.length + ').', 'info');
    }).catch(function (err) {
      clients = [];
      renduTableau();
      afficherMessage('Impossible de charger la liste : ' + String(err && err.message ? err.message : err), 'erreur');
    });
  }

  // ── Inscription ─────────────────────────────────────────────────────────
  function lireTextareaLignes(id) {
    var el = document.getElementById(id);
    var valeur = el.value || '';
    return valeur.split(/\n/).map(function (l) { return l.trim(); }).filter(function (l) { return l !== ''; });
  }

  // Lot C (contrat unique) : le serveur attend `expire_le` en secondes epoch (valider_perimetre) ; le champ
  // datetime-local rend "AAAA-MM-JJTHH:MM", refuse tel quel ("expire_le invalide").
  function versEpoch(valeurLocale) {
    if (!valeurLocale) { return null; }
    var ms = new Date(valeurLocale).getTime();
    return isNaN(ms) ? null : Math.floor(ms / 1000);
  }

  function versChampLocal(epoch) {
    if (epoch === null || epoch === undefined || epoch === '') { return ''; }
    var d = new Date(Number(epoch) * 1000);
    if (isNaN(d.getTime())) { return ''; }
    var deux = function (n) { return (n < 10 ? '0' : '') + n; };
    return d.getFullYear() + '-' + deux(d.getMonth() + 1) + '-' + deux(d.getDate()) + 'T' + deux(d.getHours()) + ':' + deux(d.getMinutes());
  }

  elFormInscription.addEventListener('submit', function (evt) {
    evt.preventDefault();
    var corps = {
      action: 'inscrire',
      client_id: document.getElementById('cid-client-id').value.trim(),
      client_name: document.getElementById('cid-client-name').value.trim(),
      redirect_uris: lireTextareaLignes('cid-redirect-uris'),
      perimetre: {
        ring: document.getElementById('cid-ring').value,
        outils: lireTextareaLignes('cid-outils'),
        write_paths: lireTextareaLignes('cid-chemins'),
        expire_le: versEpoch(document.getElementById('cid-expiration').value)
      }
    };
    api('POST', corps).then(function (reponse) {
      afficherBandeauAccord(true);
      afficherMessage('Inscription demandee. En attente de ton accord au tray.', 'info');
      elFormInscription.reset();
      return chargerListe();
    }).catch(function (err) {
      afficherBandeauAccord(false);
      var desc = err && err.errorJson && err.errorJson.error_description ? err.errorJson.error_description : String(err && err.message ? err.message : err);
      afficherMessage('Inscription refusee : ' + desc, 'erreur');
    });
  });

  // ── Édition du périmètre ───────────────────────────────────────────────
  function ouvrirEditionPerimetre(client) {
    document.getElementById('perim-client-id').value = client.client_id || '';
    document.getElementById('perim-ring').value = (client.perimetre && client.perimetre.ring !== undefined) ? String(client.perimetre.ring) : '1';
    document.getElementById('perim-outils').value = (Array.isArray(client.perimetre && client.perimetre.outils) ? client.perimetre.outils : []).join('\n');
    document.getElementById('perim-chemins').value = (Array.isArray(client.perimetre && client.perimetre.write_paths) ? client.perimetre.write_paths : []).join('\n');
    document.getElementById('perim-expiration').value = versChampLocal(client.perimetre && client.perimetre.expire_le);
    elFormulairePerimetre.removeAttribute('hidden');
    elFormulairePerimetre.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
  }

  elBtnAnnulerPerimetre.addEventListener('click', function () {
    elFormulairePerimetre.setAttribute('hidden', '');
    elFormPerimetre.reset();
  });

  elFormPerimetre.addEventListener('submit', function (evt) {
    evt.preventDefault();
    var cid = document.getElementById('perim-client-id').value;
    var corps = {
      action: 'modifier',
      client_id: cid,
      perimetre: {
        ring: document.getElementById('perim-ring').value,
        outils: lireTextareaLignes('perim-outils'),
        write_paths: lireTextareaLignes('perim-chemins'),
        expire_le: versEpoch(document.getElementById('perim-expiration').value)
      }
    };
    api('POST', corps).then(function (reponse) {
      afficherBandeauAccord(true);
      afficherMessage('Modification du perimetre demandee. En attente de ton accord au tray.', 'info');
      elFormulairePerimetre.setAttribute('hidden', '');
      elFormPerimetre.reset();
      return chargerListe();
    }).catch(function (err) {
      afficherBandeauAccord(false);
      var desc = err && err.errorJson && err.errorJson.error_description ? err.errorJson.error_description : String(err && err.message ? err.message : err);
      afficherMessage('Modification refusee : ' + desc, 'erreur');
    });
  });

  // ── Révocation (lot + unitaire) ────────────────────────────────────────
  function demanderRevocation(clientIds, nomAffiche) {
    var listeIds = Array.isArray(clientIds) ? clientIds : [clientIds];
    var noms = Array.isArray(nomAffiche) ? nomAffiche : [nomAffiche || ''];
    var resume = 'Révoquer ' + listeIds.length + ' client(s) :\n' + listeIds.map(function (cid, i) {
      return '- ' + String(cid) + (noms[i] ? ' (' + String(noms[i]) + ')' : '');
    }).join('\n');
    elResumeRevocation.textContent = resume;
    elDialogRevocation.showModal();

    elBtnAnnulerRevocation.onclick = function () { elDialogRevocation.close(); };
    elDialogRevocation.addEventListener('click', function (evt) {
      if (evt.target === elDialogRevocation) elDialogRevocation.close();
    }, { once: true });

    // Le bouton submit du dialog : gestion ci-dessous (form method="dialog")
    elDialogRevocation.querySelector('form').addEventListener('submit', function (evt) {
      evt.preventDefault();
      elDialogRevocation.close();
      executerRevocation(listeIds);
    }, { once: true });
  }

  function executerRevocation(clientIds) {
    api('POST', { action: 'revoquer', client_ids: clientIds }).then(function (reponse) {
      afficherBandeauAccord(true);
      afficherMessage('Revocation de ' + clientIds.length + ' client(s) demandee. En attente de ton accord au tray.', 'info');
      selection.clear();
      return chargerListe();
    }).catch(function (err) {
      afficherBandeauAccord(false);
      var desc = err && err.errorJson && err.errorJson.error_description ? err.errorJson.error_description : String(err && err.message ? err.message : err);
      afficherMessage('Revocation refusee : ' + desc, 'erreur');
    });
  }

  elBtnRevoquerSelection.addEventListener('click', function () {
    var ids = Array.from(selection);
    var noms = ids.map(function (cid) {
      var c = clients.find(function (x) { return x.client_id === cid; });
      return c ? c.client_name : '';
    });
    demanderRevocation(ids, noms);
  });

  elSelectAll.addEventListener('change', function () {
    if (elSelectAll.checked) {
      clients.forEach(function (c) { selection.add(c.client_id); });
    } else {
      selection.clear();
    }
    miseAJourSelection();
    renduTableau();
  });

  // ── Filtres ─────────────────────────────────────────────────────────────
  elFiltreOrigine.addEventListener('change', renduTableau);
  elFiltreEtat.addEventListener('change', renduTableau);

  elBtnRafraichir.addEventListener('click', chargerListe);

  // ── Démarrage ───────────────────────────────────────────────────────────
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', chargerListe);
  } else {
    chargerListe();
  }
})();
