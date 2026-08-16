document.addEventListener('DOMContentLoaded', () => {
  // File preview & client validation for forms with class .upload-form
  document.querySelectorAll('form.upload-form').forEach(form => {
    const input = form.querySelector('input[type=file]');
    const preview = form.querySelector('.preview-area');
    const drop = form.querySelector('.file-drop');
    const MAX = 10 * 1024 * 1024; // 10MB

    function showPreview(file){
      if(!file) return;
      const reader = new FileReader();
      reader.onload = e => {
        if(preview) preview.innerHTML = `<img src="${e.target.result}" class="thumb rounded shadow" />`;
      };
      reader.readAsDataURL(file);
    }

    if(drop){
      ['dragenter','dragover'].forEach(ev => {
        drop.addEventListener(ev, ev2 => { ev2.preventDefault(); drop.classList.add('dragging'); });
      });
      ['dragleave','drop'].forEach(ev => {
        drop.addEventListener(ev, ev2 => { ev2.preventDefault(); drop.classList.remove('dragging'); });
      });
      drop.addEventListener('drop', ev => {
        if(ev.dataTransfer.files && ev.dataTransfer.files[0]){
          input.files = ev.dataTransfer.files;
          showPreview(ev.dataTransfer.files[0]);
        }
      });
    }

    if(input){
      input.addEventListener('change', e => {
        const f = e.target.files && e.target.files[0];
        if(!f) return;
        if(f.size > MAX){
          alert('Le fichier dépasse 10MB — choisissez un fichier plus petit.');
          e.target.value = '';
          return;
        }
        const ext = f.name.split('.').pop().toLowerCase();
        if(!['png','jpg','jpeg'].includes(ext)){
          alert('Type de fichier non autorisé — PNG/JPG/JPEG seulement.');
          e.target.value = '';
          return;
        }
        showPreview(f);
      });
    }
  });

  // Password toggle buttons
  document.querySelectorAll('[data-toggle="toggle-password"]').forEach(btn => {
    btn.addEventListener('click', () => {
      const target = btn.getAttribute('data-target');
      const input = document.querySelector(target);
      if(!input) return;
      if(input.type === 'password'){
        input.type = 'text';
        btn.textContent = 'Masquer';
      } else {
        input.type = 'password';
        btn.textContent = 'Afficher';
      }
    });
  });

  // Password strength simple meter
  function strengthLabel(score){
    if(score < 2) return 'faible';
    if(score < 4) return 'moyen';
    return 'fort';
  }
  function scorePassword(p){
    let score = 0;
    if(p.length >= 8) score++;
    if(/[A-Z]/.test(p)) score++;
    if(/[0-9]/.test(p)) score++;
    if(/[^A-Za-z0-9]/.test(p)) score++;
    return score;
  }
  const pwd = document.getElementById('password');
  const pwdVal = document.getElementById('password-strength-val');
  if(pwd && pwdVal){
    pwd.addEventListener('input', e => {
      const s = scorePassword(e.target.value);
      pwdVal.textContent = strengthLabel(s);
    });
  }

  // Modal handling: data-modal-target attributes
  document.querySelectorAll('[data-modal-open]').forEach(btn => {
    btn.addEventListener('click', () => {
      const target = btn.getAttribute('data-modal-open');
      const modal = document.getElementById(target);
      if(modal) modal.classList.remove('hidden');
    });
  });
  document.querySelectorAll('[data-modal-close]').forEach(btn => {
    btn.addEventListener('click', () => {
      const target = btn.getAttribute('data-modal-close');
      const modal = document.getElementById(target);
      if(modal) modal.classList.add('hidden');
    });
  });

  // Copy to clipboard for signature text areas
  document.querySelectorAll('[data-clipboard-target]').forEach(btn => {
    btn.addEventListener('click', () => {
      const target = btn.getAttribute('data-clipboard-target');
      const el = document.querySelector(target);
      if(el){
        navigator.clipboard.writeText(el.textContent || el.value || '');
        btn.innerText = 'Copié ✓';
        setTimeout(() => btn.innerText = 'Copier', 1500);
      }
    });
  });
});
