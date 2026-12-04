/* Session and character creation: the two screens before play begins. */
(function () {
  'use strict';
  const WG = window.WG;
  const $ = WG.$, esc = WG.esc;
  let classes = [];

  function showClassNote() {
    const c = classes.find(x => x.id === $('cClass').value);
    $('cDesc').textContent = c && c.description ? c.description : '';
  }
  async function loadClasses() {
    const j = await WG.get('/api/player/options');
    classes = j.classes || [];
    $('cClass').innerHTML = classes.map(c => '<option value="' + esc(c.id) + '">' + esc(c.label || c.id) + '</option>').join('');
    showClassNote();
  }
  $('cClass').addEventListener('change', showClassNote);

  $('cMake').addEventListener('click', async () => {
    $('cMake').disabled = true;
    const j = await WG.post('/api/player/create', {player: WG.PLAYER, spec: {name: $('cName').value || 'Adventurer', classes: [$('cClass').value]}});
    $('cMake').disabled = false;
    $('createMsg').textContent = j.ok ? 'Created. Choose an action.' : j.error;
    $('createMsg').className = 'msg ' + (j.ok ? 'good' : 'bad');
    if (j.ok) await WG.refresh();
  });
  $('startRetry').addEventListener('click', async () => {
    $('sessionMsg').textContent = 'Checking...';
    await WG.refresh();
  });

  WG.screens.start = {
    // the page could not reach the game at all
    fail: function (message) {
      WG.state = null;
      $('sessionMsg').textContent = message;
      $('sessionMsg').className = 'msg bad';
      $('startActions').hidden = false;
      WG.layoutState();
      $('placeName').textContent = 'No answer';
      WG.setGoal('Next', 'Check that the studio is running, then check again');
    },
    onState: async function (state) {
      if (!state.started) {
        $('sessionMsg').textContent = 'No session yet. Start one in the studio first.';
        $('sessionMsg').className = 'msg';
        $('startActions').hidden = false;
        return;
      }
      $('sessionMsg').textContent = typeof state.cycle === 'number' ? WG.clockOf(state.cycle) + '.' : 'A session is running.';
      $('sessionMsg').className = 'msg';
      $('startActions').hidden = true;
      if (!state.character) {
        $('createMsg').textContent = state.fallen ? 'Your character has fallen. Create another to continue.' : '';
        $('createMsg').className = 'msg';
        if (!$('cClass').options.length) await loadClasses();
      }
    },
  };
})();
