// Simple drag & drop enhancement for upload fields
document.addEventListener('DOMContentLoaded', function(){
  document.querySelectorAll('input[type=file]').forEach(inp => {
    const zone = inp.closest('form')
    if(!zone) return;
    zone.addEventListener('dragover', e => { e.preventDefault(); zone.classList.add('ring-2', 'ring-indigo-300'); });
    zone.addEventListener('dragleave', e => { zone.classList.remove('ring-2', 'ring-indigo-300'); });
    zone.addEventListener('drop', e => { e.preventDefault(); zone.classList.remove('ring-2', 'ring-indigo-300');
      if(e.dataTransfer.files.length) inp.files = e.dataTransfer.files;
    });
  });
});
