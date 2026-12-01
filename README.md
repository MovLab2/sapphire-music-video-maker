# Music Video

A music video from one text file: the song, the look of the people in it, and a list of shots. The plugin writes the
song, times every shot to the words as they were actually sung, draws the first frame of each shot, films it with her
lips on the words, joins it all under the song, checks the result and makes a thumbnail. Everything is made on your
own computer through ComfyUI.

A person can do all of it on the page (Apps > Music Video), the AI can do all of it with her tools, and they can do
it together: both work on the same file.

## What it needs

- ComfyUI, recent, running, with the ComfyUI plugin turned on in Sapphire.
- An NVIDIA card of 16 GB or more. On 16 GB the video model does not fit on the card whole, so ComfyUI keeps part of
  it in the computer's memory: the computer then needs 32 GB of memory (64 GB is comfortable), and takes run about a
  tenth slower (measured on a 32 GB card held down to 15 GB free). The song model needs about 10 GB.
- Linux or Windows with conda (Miniconda). Windows has not been tried yet.
- About 65 GB of models. **Get everything** on the Setup tab fetches them all, one after another, and builds the
  environment the song model runs in. A model you already have in ComfyUI's folders (under its own name or one of the
  other builds of it, in any subfolder) is found and used; nothing is ever written over, and every file is checked
  against the sha256 Hugging Face gives for it:
  - LTX-2.5 (the video), 40 GB, into ComfyUI's models folder. Its page asks for a Hugging Face account: agree to its
    licence there once and paste a token on the Setup tab.
  - Qwen-Image-2.1 (the stills), 17 GB, into ComfyUI's models folder.
  - YuE2-3B (the song), 8 GB, and an environment of its own that the plugin builds.
  - A speech recogniser, 1.6 GB.
- ComfyUI on another computer works for making videos, but nothing can be downloaded into it from here: the Setup
  tab lists the files and their addresses instead.

A three-minute video is about an hour of rendering on an RTX 5090.

## Using it

**New video.** Give a title for an empty file, or say what the video is about and the AI writes the song and the
shots for you to edit.

**The tabs.** Video (the finished video, and a strip of its shots to jump between), Song, Look, Places and Shots are
the file as a form; Code is the same file as text. Save, Make and going to or from Code write the file first. The
format is in [GUIDE.md](GUIDE.md).

**Export and import.** Code and Video have Export: the file alone (.yaml), or to share (.zip: the file, the pictures
its cast uses and a song you brought). + New video imports either. Nothing here is written over: a picture of the
same name that is not the same picture comes in under a new name, and a title that is taken gets a number.

**Make stills** draws every picture and stops, for a look before the slow part. Click a draft to use it, or Draw
again. **Make video** does everything; only what changed since last time is made again, so fixing one shot costs one
shot.

**Each shot** is a row with its still and its time; it opens to show its still, its clip, what the checks flagged, and a note from the judge or from the AI.
Thumbs up, thumbs down with a few words, Film again, or change the row's words and Make video again.

**The song.** Four takes are made and the one whose words a speech recogniser heard best is used. Nobody but you can
hear them: play the takes and pick another if you like. Or bring a song of your own (Use my own song).

**I watched the whole video.** The checks measure joins, stray cuts and the camera creeping in, and the judge looks at
eight frames of a take. Neither sees everything. Watch it before you post it.

## The AI

With the plugin's tools in her toolset she can write a video, have it made, look at the stills and the takes, pick
drafts, redo shots and leave notes on rows. A job runs in the background and her chat is told when it ends. Ask her
in a chat, or give a scheduled task the idea ("make tonight's video about ..."). She can open the page beside the
chat for you.

Settings > Plugins > Music Video has **Your rules for every video**: she reads them with the guide, and so does the
judge.

Music videos are not made from a private chat: the files live outside it.

## Other models

Settings > Plugins > Music Video > Advanced, or the Setup tab:

- **Stills workflow**: one of your image workflows in the ComfyUI plugin. With two picture inputs it keeps her face
  as the built-in one does; with one, less well; with none she is drawn from words alone.
- **Video workflow**: one of your video workflows that starts from a picture. It is not given the song, so nobody's
  lips follow the words, and every take is as long as that workflow's clip: a video cut to the song, not sung.
- **Your own song**: tick it on the video's page and upload the file.

## Where things are kept

- `user/musicvideo/<video>/`: the file, your picks, the finished video, the thumbnail and the report.
- `user/musicvideo/_pictures/`: pictures of people a cast may name.
- `user/models/musicvideo/work/<video>/`: every take, still, clip and sheet, about a gigabyte a video. Backups skip
  it; all of it can be made again from the file.

## Licences

The plugin's code is MIT. It ships no model. What the models allow is theirs to say; read them before you earn money
with a video.

- YuE2-3B (the song): CC BY-NC 4.0 on the weights, with an added permission (2026-09-16) for individual creators to
  publish, sell and monetize what they make with it. Companies need a licence.
- LTX-2.5 (the video): free for use below ten million dollars of yearly revenue.
- Qwen-Image-2.1 (the stills): a research licence. Its makers have said the pictures are the user's, but the licence
  itself does not allow commercial use of the model, and the two have not been squared.
