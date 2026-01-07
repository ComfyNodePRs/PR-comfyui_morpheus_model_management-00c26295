# Morpheus Model Management - ComfyUI Custom Node

Un nodo personalizzato per ComfyUI che consente di sfogliare una libreria locale di immagini di talent con interfaccia gallery, filtri avanzati e output multipli.

## 🎯 Caratteristiche

- **Gallery Visuale**: Interfaccia card-based per navigare i talent
- **Filtri Avanzati**: Filtra per nome, tag, genere, età, etnia e altre caratteristiche
- **Ricerca Intelligente**: Ricerca con logica OR/AND per i tag
- **Cache Thumbnails**: Generazione automatica di miniature per performance ottimali
- **Output Multipli**: IMAGE tensor, STRING descrizione, DICT metadati
- **Modalità Flexibili**: Catalog JSON o Folder Scan automatico
- **Responsive Design**: Interfaccia ottimizzata per diversi schermi

## 📁 Struttura File

```
comfyui_morpheus_model_management/
├─ __init__.py                 # Registrazione nodo ComfyUI
├─ morpheus_model_management.py # Implementazione nodo principale  
├─ schema.py                   # Schema dati e validazione
├─ catalog/
│  ├─ catalog.json            # Catalogo talent con metadati
│  ├─ images/                 # Cartella immagini talent
│  └─ .thumbnails/            # Cache thumbnails automatiche
├─ web/
│  ├─ index.html             # Interfaccia web principal
│  ├─ ui.js                  # Logica JavaScript gallery
│  └─ styles.css             # Stili CSS responsive
└─ README.md                 # Questo file
```

## 🚀 Installazione

1. Copia la cartella `comfyui_morpheus_model_management` in:
   ```
   ComfyUI/custom_nodes/comfyui_morpheus_model_management/
   ```

2. Riavvia ComfyUI

3. Il nodo "Morpheus Model Management" sarà disponibile nella categoria "Morpheus/Talent"

## 📖 Utilizzo

### Configurazione Base

1. Aggiungi il nodo **Morpheus Model Management** al tuo workflow
2. Connetti gli input MODEL e CLIP dal tuo checkpoint loader
3. Configura i parametri:
   - **Source Mode**: "Catalog JSON" o "Folder Scan"
   - **Catalog Path**: percorso al file catalog.json
   - **Images Folder**: cartella contenente le immagini
   - **Thumbnail Size**: dimensione miniature (100-300px)

### Filtri Disponibili

- **Name Filter**: Ricerca per nome talent
- **Tag Filter**: Filtra per tag con logica OR/AND
- **Gender**: male, female, non_binary, other
- **Age Group**: child, teen, young_adult, adult, mature, senior  
- **Ethnicity**: caucasian, african, asian, hispanic, mixed, middle_eastern, other

### Output del Nodo

1. **IMAGE**: Tensor immagine del talent selezionato
2. **STRING**: Descrizione generata automaticamente o custom
3. **DICT**: Metadati completi (ID, attributi, statistiche)

## 🗂️ Schema Catalog.json

```json
{
  "version": "1.0",
  "description": "Morpheus Model Management Talent Catalog",
  "talents": [
    {
      "id": "talent_lia_001",
      "name": "Lia",
      "gender": "female",
      "age_group": "young_adult", 
      "ethnicity": "mixed",
      "skin_tone": "light_warm",
      "hair_color": "brown_auburn",
      "hair_style": "long_wavy",
      "eye_color": "green",
      "body_type": "slim_tall",
      "freckles": true,
      "tags": ["editorial", "sporty"],
      "description": "Young adult with soft waves and light freckles, editorial look.",
      "image_path": "images/lia_001.jpg",
      "copyright": "Morpheus Model Management"
    }
  ]
}
```

## 🔧 Modalità Folder Scan

Se non hai un catalog.json, il nodo può scansionare automaticamente una cartella di immagini:

1. Imposta **Source Mode** su "Folder Scan"
2. Metti le immagini nella cartella `catalog/images/`
3. Il nodo genererà automaticamente un catalog_autogen.json
4. Potrai successivamente modificare i metadati

## 🎨 Interfaccia Web

L'interfaccia gallery è accessibile tramite l'embed del nodo e offre:

- **Grid View**: Cards con thumbnail, nome e attributi principali
- **Preview Panel**: Anteprima dettagliata con tutti i metadati
- **Filters Toolbar**: Controlli per filtrare e cercare
- **Pagination**: Navigazione per large catalogs
- **Selection**: Click su card per selezionare, button per confermare

## 🚦 Formato Immagini Supportate

- JPG/JPEG
- PNG  
- BMP
- TIFF
- WebP

## ⚡ Performance

- **Lazy Loading**: Le thumbnails vengono caricate dinamicamente
- **Caching**: Le miniature vengono salvate in `.thumbnails/`
- **Pagination**: Caricamento a blocchi per cataloghi grandi
- **Ottimizzazione**: Compressione JPEG per thumbnails

## 🔍 Troubleshooting

### Problema: Nodo non appare in ComfyUI
- Verifica che tutti i file siano nella cartella corretta
- Controlla i log di ComfyUI per errori di import
- Riavvia completamente ComfyUI

### Problema: Immagini non caricate
- Verifica che le immagini esistano nel percorso specificato
- Controlla che i formati siano supportati
- Rigenera le thumbnails con refresh_thumbnails=True

### Problema: Catalog non valido
- Valida la sintassi JSON con un validator online
- Controlla che tutti i campi obbligatori siano presenti (id, name, image_path)
- Usa la modalità Folder Scan per generare un catalog di base

## 🎯 Esempi di Workflow

### Workflow Base - Selezione Talent
```
CheckpointLoader → MorpheusModelManagement → KSampler
                                    ↓
                              CLIPTextEncode
```

### Workflow Avanzato - Con Filtri
```
CheckpointLoader → MorpheusModelManagement (filtrato) → LoRA → KSampler
                           ↓
                    STRING output → Prompt enhancement
```

## 🔮 Roadmap Future

- Multi-select con output lista
- Editor metadati integrato  
- Import/export preferiti
- Integrazione con AI tagging
- API per sincronizzazione esterna
- Supporto video thumbnails

## 📄 Licenza

GPL-3.0 License - Libero per uso e modifiche

## 🙏 Crediti

Sviluppato per la community ComfyUI
Ispirato dai progetti Local LoRA Gallery e Civitai Gallery