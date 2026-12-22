# Fireworks - Gradescope Large File Viewer

A browser extension that enhances the Gradescope experience by allowing you to preview large Jupyter notebooks directly in the browser without downloading them. Works on both Chrome and Firefox.

## Problem Statement

Gradescope hides notebook files larger than 1MB and displays the message **"Large file hidden. You can download it using the button above."** instead of showing the notebook content. This extension solves this issue by:

- Automatically detecting and loading large `.ipynb` notebook files
- Providing an in-browser preview without requiring downloads
- Enabling seamless grading workflow for large notebook submissions
- Supporting files of any size through parallel multi-chunk downloading

## Features

1. **Preview Large Notebook**: View Jupyter notebooks directly in Gradescope without downloading. Automatically skips PDF files and only processes actual `.ipynb` notebooks.

   ![Main View](img/main.png)
   ![Notebook Preview](img/preview.png)

2. **User-Defined Multi-Chunks Download**: Configure parallel download connections (1-50) for faster loading. Default is 20 connections with real-time progress bar.

3. **Jump to Question Keywords**: Define search keywords in settings (e.g., "6.2.1") that automatically highlight and scroll to when notebook opens - works like Ctrl+F but automatic.

4. **Switch Page with 'z' Without Closing Window**: Navigate between student submissions using Gradescope's 'z' key. The viewer automatically reloads with the new student's notebook.

5. **Gradescope Autopilot Grading (Optional)**: From the ⚙️ settings panel, enable an autopilot that repeatedly applies a chosen numeric rubric option (0–9) and triggers Gradescope's built-in **`z`** shortcut to move to the next ungraded submission. This works on grading pages for both the Chrome and Firefox versions.

   ![Download Progress](img/download.png)

## Local LLM Auto-Grading (with vLLM and Gemma 4)

Fireworks includes a powerful AI-assisted grading feature that can evaluate student answers based on a rubric you provide, running completely locally on your machine using vLLM and large language models like Google's Gemma 4.

### 1. Setup vLLM Server Locally

To use this feature, you first need to start a local OpenAI-compatible inference server. We recommend using `vLLM` with the `google/gemma-4-31B-it` model. 

Open your terminal and run (make sure you have a GPU with sufficient VRAM):

```bash
# For Gemma-4-31B-it (requires ~24GB+ VRAM, limit context length to save memory)
python -m vllm.entrypoints.openai.api_server --host 127.0.0.1 --port 8000 --model google/gemma-4-31B-it --enforce-eager --max-model-len 32768
```

### 2. Configure Fireworks in Gradescope

1. Navigate to a Gradescope question grading page.
2. Click on a student's answer text box. The Fireworks grading popup will appear.
3. **Set the Question:** Paste the exam question into the "Question" box.
4. **Set the Rubric:** Add rows for each grading criteria with the corresponding point values. The extension automatically maps these to keyboard shortcuts (1, 2, 3...).
5. **vLLM Configuration:** 
   - Model Name: `google/gemma-4-31B-it`
   - URL: `http://localhost:8000/v1/chat/completions` (Important: use the `/chat/completions` endpoint for instruction-tuned models).
6. **Auto-advance (Optional):** Check the "Auto-advance" box if you want the extension to grade, apply the score, and immediately move to the next submission automatically. If unchecked, you can manually review the score and click "Next submission" to apply it and proceed.

### 3. Start Grading

Click **"Grade Answer"**. The extension will send the student's answer, the question, and your rubric to your local vLLM server. The model will evaluate the response, choose a point value from your rubric, and the extension will automatically simulate Gradescope keyboard shortcuts to apply the score!

## Remote Inkling 2 Mini (GPU machine over SSH)

`inkling_server.py` serves `thinkingmachines/Inkling-2-Mini` with the same OpenAI-style API as vLLM, so the extension and `grade_student_pvalue_answers_gemma.py` can use it unchanged. It runs on transformers (vLLM is not needed), uses about 53 GB of GPU memory, takes about 50 s to load, and generates about 10 tokens/s.

1. On the GPU machine (inside `tmux` so it keeps running after you log out):

   ```bash
   tmux new -s inkling ./serve_inkling.sh
   ```

   It listens on `127.0.0.1:8000` only, so nothing is exposed to the network.

2. On your laptop, forward the port over SSH and leave this running:

   ```bash
   ssh -N -L 8000:127.0.0.1:8000 <user>@<gpu-machine>
   ```

   In VS Code Remote-SSH you can instead add port 8000 in the **Ports** panel.

3. In the extension, click **Use Inkling 2 Mini** (Firefox), or set Model Name `thinkingmachines/Inkling-2-Mini` and URL `http://127.0.0.1:8000/v1/chat/completions`.

   For the batch script:

   ```bash
   python grade_student_pvalue_answers_gemma.py --input answers.json \
     --base-url http://127.0.0.1:8000/v1 --model thinkingmachines/Inkling-2-Mini --timeout 900
   ```

   A batch of 64 answers is one long reply (a few minutes at 10 tokens/s), so raise `--timeout` or lower `--batch-size`.

**Thinking.** Inkling normally thinks before answering, which would use up the extension's 120-token reply limit. The server therefore answers directly unless the request sets `"reasoning_effort"` (`"low"`, `"medium"`, `"high"`). Thinking can grade borderline answers better but takes about 5x longer; the thinking text comes back in `message.reasoning_content`.

## Installation

### Chrome Installation

1. Open Chrome and navigate to `chrome://extensions/`
2. Enable **Developer mode** (toggle in the top-right corner)
3. Click **"Load unpacked"**
4. Select the `chrome-extension` folder (the one containing `manifest.json`)
5. The extension will be loaded and ready to use!

**Note**: Chrome version uses Manifest V3 and has been tested.

### Firefox Installation

#### Method 1: Temporary Installation (Recommended for Testing)

1. Open Firefox and navigate to `about:debugging`
2. Click **"This Firefox"** in the left sidebar
3. Click **"Load Temporary Add-on..."**
4. Navigate to the `firefox-addon` folder and select the `manifest.json` file
5. The extension will be loaded temporarily (until Firefox restarts)

**Note**: Firefox version has been tested under debug mode.

#### Method 2: Using .xpi File (Currently Not Available)

**Note**: The `.xpi` file is not signed, so it cannot be installed in Firefox without special developer settings. Use Method 1 (Temporary Installation) instead for now.

If you have a pre-built `.xpi` file and want to install unsigned extensions:
1. Open Firefox and navigate to `about:config`
2. Search for `xpinstall.signatures.required`
3. Set it to `false` (not recommended for security reasons)
4. Then you can install the `.xpi` file by:
   - Pressing `Ctrl+Shift+A` (or `Cmd+Shift+A` on Mac) to open Add-ons Manager
   - Dragging and dropping the `.xpi` file into Firefox
   - Clicking **"Add"** to install

**Warning**: Disabling signature requirements reduces browser security. Only do this in development/test environments.

## Usage

1. Navigate to a Gradescope assignment page with notebook submissions
2. Look for the **🎆 Preview Notebook** button next to notebook download links
3. Click the button to open the notebook viewer
4. Use the **⚙️** gear icon to configure:
   - Parallel download connections (1-50)
   - Search keywords for auto-jump feature
   - Gradescope autopilot grading (rubric option number, start/stop)
5. When grading multiple submissions:
   - Open the notebook viewer for the first student
   - Press **'z'** to navigate to the next student
   - The viewer automatically reloads with the new student's notebook
6. (Optional) On a Gradescope grading page, open the ⚙️ panel, choose a rubric option number (0–9), and click **Start autopilot** to let Fireworks repeatedly apply that option and press **`z`** for you until you stop it.

## Settings

Access settings by clicking the **⚙️** gear icon on the Gradescope page.

![Settings Panel](img/setting.png)

### Parallel Connections
- Range: 1-50 connections
- Higher values = faster download but more network usage
- Recommended: 20 (default)
- Useful for very large notebooks (>50MB)
- Automatically uses single connection for small files (<1MB)

### Search Text
- Enter keywords to automatically jump to when notebook opens
- Examples: "6.2.1", "Question 3", "Part A"
- Case-insensitive search
- Automatically highlights and scrolls to first match
- Works with markdown headers, code cells, and output text

### Gradescope Autopilot Grading
- Available from the ⚙️ settings panel on Gradescope grading pages (Chrome and Firefox).
- Enter a single-digit rubric option (0–9) to apply to all remaining ungraded submissions for the current question.
- Click **Start autopilot** to begin, and **Stop autopilot** (or close the page) to cancel.
- Autopilot simulates pressing the rubric number key followed by Gradescope's **`z`** shortcut to move to the next ungraded submission. Use with care.

## Technical Details

- **Manifest Version**: 
  - Chrome: Manifest V3 (uses service worker)
  - Firefox: Manifest V2 (uses persistent background script)
- **Content Script**: Injected on Gradescope pages at document_start
- **Background Script**: Handles notebook fetching with parallel downloads and CORS bypass
  - Chrome: Service worker (non-persistent)
  - Firefox: Persistent background script
- **Storage**: Uses browser's local storage for settings persistence
- **CORS**: Background script handles cross-origin requests to S3
- **File Detection**: Validates file type (PDF vs notebook) before parsing
- **Navigation**: Monitors URL changes and SPA navigation for auto-reload
- **Browser API**: Uses browser-specific APIs (Chrome/Firefox compatible)

## Browser Compatibility

- ✅ Chrome (tested, uses Manifest V3)
- ✅ Firefox (tested under debug mode, uses Manifest V2)
- Both versions are in separate folders:
  - `chrome-extension/` - Chrome version (Manifest V3)
  - `firefox-addon/` - Firefox version (Manifest V2)

## Known Issues & Solutions

- **PDF files**: The extension automatically detects and skips PDF files. Only actual `.ipynb` notebooks will be previewed.
- **Large files**: Use higher parallel connections (30-50) for files >100MB
- **Search not working**: Make sure the keyword exists in the notebook. The search is case-insensitive and works with rendered markdown.
- **Firefox temporary add-on**: Remember that temporary add-ons are removed when Firefox restarts. Reload after restart.
- **Markdown Rendering**: Some markdown is not render correctly.

## Development

This extension is designed for debug/development use.

## Troubleshooting

### General Issues

- **Notebooks not showing**: Check browser console for errors (F12 → Console tab)
- **Download slow**: Increase parallel connections in settings (try 30-50 for large files)
- **Search not working**: Ensure keyword exists in notebook and check spelling
- **PDF error messages**: The extension correctly identifies PDFs. Look for actual `.ipynb` file links.
- **Auto-reload not working**: Make sure you're using Gradescope's 'z' key navigation, not browser back/forward

### Chrome-Specific

- **Extension not loading**: Make sure Developer mode is enabled in `chrome://extensions/`
- **Extension disabled**: Check for errors in `chrome://extensions/` and reload if needed

### Firefox-Specific

- **Extension not loading**: Make sure you're using `about:debugging` and loading the `manifest.json` file
- **Extension removed after restart**: This is normal for temporary add-ons. Reload it from `about:debugging`

## Building Firefox .xpi File

To create a distributable `.xpi` file for Firefox:

1. Zip all files in the `firefox-addon` directory (manifest.json, content.js, background.js, styles.css)
2. Rename the `.zip` file to `.xpi`
3. **Note**: The `.xpi` file is not signed, so it cannot be installed normally. You would need to disable signature requirements in Firefox (`about:config` → `xpinstall.signatures.required` = `false`), which is not recommended for security reasons. Use the temporary installation method (Method 1) instead.

## File Structure

```
/
├── chrome-extension/      # Chrome version
│   ├── manifest.json
│   ├── content.js
│   ├── background.js
│   └── styles.css
├── firefox-addon/         # Firefox version
│   ├── manifest.json
│   ├── content.js
│   ├── background.js
│   └── styles.css
└── *.xpi                   # Pre-built Firefox extension (if available)
```

## License

Debug/Development use only. Not for browser store distribution (unless properly signed and packaged).

# fireworks
