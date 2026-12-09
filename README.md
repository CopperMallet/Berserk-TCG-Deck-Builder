# Berserk-TCG-Deck-Builder

Tired of manually creating decks?
Introducing the first deck builder for berserk TCG

<img width="1677" height="985" alt="image" src="https://github.com/user-attachments/assets/9558c70f-79db-4683-8c00-7ed628270ca1" />

Features
----------
* search and filter through all 488 translated berserk TCG cards
* save and load decks files
* export decks directly to tabletop simulator 
* export decklists in plain text
* custom theme support 

Installation 
--------------
build for windows 64 bit in available in the [Releases page](https://github.com/CopperMallet/Berserk-TCG-Deck-Builder/releases/)
mac and linux builds coming soon 

Links
------------
the mod:

https://steamcommunity.com/sharedfiles/filedetails/?id=2666350489

Join the discord:

https://discord.com/invite/ex5sqFZXEP

Build from source
-----------------
**Install python** 

https://www.python.org/downloads/

**install dependencies**
```
python -m pip install Pillow PyMuPDF pandas numpy odfpy pyinstaller
```
**build**
```
pyinstaller --onefile --windowed --noconfirm --clean -n Berserk --add-data "assets:assets" --add-data "icons:icons" --add-data "themes:themes" --add-data "export to TTS:export to TTS" --hidden-import fitz --hidden-import pandas --hidden-import numpy --hidden-import odfpy main.py
```
download assets.zip from the [Releases page](https://github.com/CopperMallet/Berserk-TCG-Deck-Builder/releases/) unzip and place them in the assets folder 




