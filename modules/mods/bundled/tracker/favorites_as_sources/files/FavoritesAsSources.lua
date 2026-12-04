local function FavoritesAsSources()
	local self = {}
	-- Define descriptive attributes of the custom extension that are displayed on the Tracker settings
	self.version = "1.0"
	self.name = "Favorites As Sources"
	self.author = "UTDZac"
	self.description = "Automatically creates and updates image sources for your favorite Pokémon to use in streaming software."
	self.github = "UTDZac/FavoritesAsSources-IronmonExtension"
	self.url = string.format("https://github.com/%s", self.github)

	-- Record the current Tracker settings to watch for when they change, and if so, update the Favorites source images.
	self.ExtSettings = {
		knownIconSet = "",
		-- Favorites 1-3
		knownFavoriteIds = "",
		-- Favorites 4+
		knownExtraFavoriteIds = "",
	}

	local EXTENSION_KEY = "FavoritesAsSources"
	local imagesFolderPath = ""
	local screenLabels = {
		trackerFaves = "Click to edit favorites:",
		extraFaves = "Extra favorites:",
	}
	local previousScreen = nil -- Used to help navigate backward from the options menu, for ease of access
	local extraFavoritesChanged = false
	local extraFavoriteIds = { -1, -1, -1, -1, -1, -1 } -- A redundant copy of extras for editing convenience

	function self.updateSettingsFromTracker()
		self.ExtSettings.knownIconSet = Options["Pokemon icon set"]
		self.ExtSettings.knownFavoriteIds = Options["Startup favorites"]
	end

	function self.saveExtensionSettings()
		TrackerAPI.saveExtensionSetting(EXTENSION_KEY, "knownIconSet", self.ExtSettings.knownIconSet)
		TrackerAPI.saveExtensionSetting(EXTENSION_KEY, "knownFavoriteIds", self.ExtSettings.knownFavoriteIds)
		self.ExtSettings.knownExtraFavoriteIds = table.concat(extraFavoriteIds, ",")
		TrackerAPI.saveExtensionSetting(EXTENSION_KEY, "knownExtraFavoriteIds", self.ExtSettings.knownExtraFavoriteIds)
	end

	function self.loadExtensionSettings()
		self.ExtSettings.knownIconSet = TrackerAPI.getExtensionSetting(EXTENSION_KEY, "knownIconSet")
		self.ExtSettings.knownFavoriteIds = TrackerAPI.getExtensionSetting(EXTENSION_KEY, "knownFavoriteIds") or ""
		self.ExtSettings.knownExtraFavoriteIds = TrackerAPI.getExtensionSetting(EXTENSION_KEY, "knownExtraFavoriteIds") or ""

		if Utils.isNilOrEmpty(tostring(self.ExtSettings.knownExtraFavoriteIds)) then
			extraFavoriteIds = { -1, -1, -1, -1, -1, -1 }
		else
			extraFavoriteIds = Utils.split(self.ExtSettings.knownExtraFavoriteIds, ",", true)
		end
		for _ = 1, 6 do
			if #extraFavoriteIds < 6 then
				table.insert(extraFavoriteIds, -1)
			end
		end
	end

	function self.getAllFavoriteIds()
		local favoriteIds = Utils.split(self.ExtSettings.knownFavoriteIds, ",", true)
		for _, extraFavoriteId in ipairs(extraFavoriteIds) do
			table.insert(favoriteIds, extraFavoriteId)
		end
		return favoriteIds
	end

	function self.haveFavoritesChanged()
		return self.ExtSettings.knownIconSet ~= Options["Pokemon icon set"]
			or self.ExtSettings.knownFavoriteIds ~= Options["Startup favorites"]
			or extraFavoritesChanged
	end

	function self.refreshFavoritesSources()
		if not self.haveFavoritesChanged() then
			return
		end

		extraFavoritesChanged = false
		self.updateSettingsFromTracker()
		self.saveExtensionSettings()
		self.saveFavoritesToImageFiles()
	end

	function self.getSourceImagePath(pokemonID)
		local iconset = Options.getIconSet()
		-- Don't use animated iconsets (sprite sheets) or old .gif iconsets (original)
		if iconset.isAnimated or (iconset.extension and iconset.extension ~= ".png") then
			iconset = Options.IconSetMap[3] -- Gen 7+ iconset
			return FileManager.buildImagePath(iconset.folder, tostring(pokemonID), iconset.extension)
		else
			return Drawing.getImagePath("PokemonIcon", tostring(pokemonID))
		end
	end

	function self.saveFavoritesToImageFiles()
		for i, favoriteId in ipairs(self.getAllFavoriteIds()) do
			local pokemonID = tonumber(favoriteId) or -1
			if PokemonData.isImageIDValid(pokemonID) then
				local imagePath = self.getSourceImagePath(pokemonID)
				if imagePath then
					local imageExtension = FileManager.extractFileExtensionFromPath(imagePath)
					local imageFilePath = string.format("%sFavorite%d.%s", imagesFolderPath, i, imageExtension)
					FileManager.CopyFile(imagePath, imageFilePath, "overwrite")
				end
			end
		end
	end

	-- EditFavoritesScreen --
	local EditFavoritesScreen = {}
	EditFavoritesScreen.Colors = {
		text = "Default text",
		highlight = "Intermediate text",
		border = "Upper box border",
		fill = "Upper box background",
	}
	EditFavoritesScreen.Buttons = {
		Back = Drawing.createUIElementBackButton(function()
			Program.changeScreenView(previousScreen or SingleExtensionScreen)
			previousScreen = nil
		end, EditFavoritesScreen.Colors.text),
	}
	-- An ordered list of favorite icon buttons
	local buttonsFavorites = {}
	for i = 1, 9 do
		local row = math.ceil(i / 3)
		local column = ((i - 1) % 3) + 1
		local buttonX = Constants.SCREEN.WIDTH + Constants.SCREEN.MARGIN + 12 + ((column - 1) * 42)
		local buttonY = Constants.SCREEN.MARGIN + 13 + ((row - 1) * 38)
		if i > 3 then
			buttonY = buttonY + 12
		end

		local button = {
			type = Constants.ButtonTypes.POKEMON_ICON,
			buttonIndex = i,
			iconId = -1,
			getIconId = function(this)
				if PokemonData.isImageIDValid(this.iconId) then
					return this.iconId, SpriteData.Types.Idle
				else
					return PokemonData.Values.QuestionMarkId, SpriteData.Types.Idle
				end
			end,
			box = { buttonX, buttonY, 32, 32 },
			updateSelf = function(this)
				-- Inefficient, but I don't care
				local favoriteIds = self.getAllFavoriteIds()
				this.iconId = tonumber(favoriteIds[this.buttonIndex] or "") or -1
			end,
			onClick = function(this)
				EditFavoritesScreen.openPokemonPickerWindow(this, this.iconId)
			end,
			-- draw = function(this, shadowcolor)
			-- 	local x, y, w, h = this.box[1], this.box[2], this.box[3], this.box[4]
			-- 	local borderColor = Theme.COLORS[this.boxColors[1]]
			-- 	gui.drawRectangle(x, y, w, h, borderColor)
			-- end,
		}
		table.insert(buttonsFavorites, button)
		EditFavoritesScreen.Buttons["Favorite" .. i] = button
	end

	for _, button in pairs(EditFavoritesScreen.Buttons) do
		if button.textColor == nil then
			button.textColor = EditFavoritesScreen.Colors.text
		end
		if button.boxColors == nil then
			button.boxColors = { EditFavoritesScreen.Colors.border, EditFavoritesScreen.Colors.fill }
		end
	end
	function EditFavoritesScreen.refreshButtons()
		for _, button in pairs(EditFavoritesScreen.Buttons or {}) do
			if type(button.updateSelf) == "function" then
				button:updateSelf()
			end
		end
	end
	function EditFavoritesScreen.checkInput(xmouse, ymouse)
		Input.checkButtonsClicked(xmouse, ymouse, EditFavoritesScreen.Buttons or {})
	end
	function EditFavoritesScreen.drawScreen()
		local canvas = {
			x = Constants.SCREEN.WIDTH + Constants.SCREEN.MARGIN,
			y = Constants.SCREEN.MARGIN,
			w = Constants.SCREEN.RIGHT_GAP - (Constants.SCREEN.MARGIN * 2),
			h = Constants.SCREEN.HEIGHT - (Constants.SCREEN.MARGIN * 2),
			text = Theme.COLORS[EditFavoritesScreen.Colors.text],
			border = Theme.COLORS[EditFavoritesScreen.Colors.border],
			fill = Theme.COLORS[EditFavoritesScreen.Colors.fill],
			shadow = Utils.calcShadowColor(Theme.COLORS[EditFavoritesScreen.Colors.fill]),
		}
		Drawing.drawBackgroundAndMargins()
		gui.defaultTextBackground(canvas.fill)

		-- Draw the canvas box
		gui.drawRectangle(canvas.x, canvas.y, canvas.w, canvas.h, canvas.border, canvas.fill)

		Drawing.drawTransparentTextbox(canvas.x + 2, canvas.y + 2, screenLabels.trackerFaves, canvas.text, canvas.fill, canvas.shadow)
		local firstIconBtn = buttonsFavorites[1]
		local extraFavesY = firstIconBtn.box[2] + firstIconBtn.box[4] + 7
		Drawing.drawTransparentTextbox(canvas.x + 2, extraFavesY, screenLabels.extraFaves, canvas.text, canvas.fill, canvas.shadow)

		-- Draw all buttons
		for _, button in pairs(EditFavoritesScreen.Buttons or {}) do
			Drawing.drawButton(button, canvas.shadow)
		end
	end

	function EditFavoritesScreen.openPokemonPickerWindow(iconButton, initPokemonID)
		if iconButton == nil then return end
		if not PokemonData.isValid(initPokemonID) then
			initPokemonID = 1
		end

		local form = ExternalUI.BizForms.createForm(Resources.StreamerScreen.PromptChooseFavoriteTitle, 330, 145)

		local allPokemon = PokemonData.namesToList()
		local pokemonName = PokemonData.Pokemon[initPokemonID].name

		form:createLabel(string.format("Favorite Pokémon #%s", iconButton.buttonIndex), 24, 10)
		local pokedexDropdown = form:createDropdown(allPokemon, 50, 30, 145, 30, pokemonName)
		form:createButton(Resources.AllScreens.Save, 200, 29, function()
			local optionSelected = ExternalUI.BizForms.getText(pokedexDropdown)
			iconButton.iconId = PokemonData.getIdFromName(optionSelected) or PokemonData.Values.QuestionMarkId
			EditFavoritesScreen.changeFavorite(iconButton.buttonIndex, iconButton.iconId)
			Program.redraw(true)
			form:destroy()
		end)
		form:createButton(Resources.AllScreens.Cancel, 120, 69, function()
			form:destroy()
		end)
	end

	function EditFavoritesScreen.changeFavorite(buttonIndex, pokemonID)
		if buttonIndex >= 1 and buttonIndex <= 3 then
			local favoriteIds = Utils.split(self.ExtSettings.knownFavoriteIds, ",", true)
			favoriteIds[buttonIndex] = tostring(pokemonID)
			Options["Startup favorites"] = table.concat(favoriteIds, ",")
			Main.SaveSettings(true)
		elseif buttonIndex >= 4 then
			extraFavoriteIds[buttonIndex - 3] = tonumber(pokemonID)
			self.ExtSettings.knownExtraFavoriteIds = table.concat(extraFavoriteIds, ",")
			extraFavoritesChanged = true
		end

		self.refreshFavoritesSources()
		EditFavoritesScreen.refreshButtons()
	end

	-- EXTENSION FUNCTIONS
	-- Executed when the user clicks the "Check for Updates" button while viewing the extension details within the Tracker's UI
	function self.checkForUpdates()
		local versionCheckUrl = string.format("https://api.github.com/repos/%s/releases/latest", self.github)
		local versionResponsePattern = '"tag_name":%s+"%w+(%d+%.%d+)"' -- matches "1.0" in "tag_name": "v1.0"
		local downloadUrl = string.format("https://github.com/%s/releases/latest", self.github)
		local compareFunc = function(a, b) return a ~= b and not Utils.isNewerVersion(a, b) end -- if current version is *older* than online version
		local isUpdateAvailable = Utils.checkForVersionUpdate(versionCheckUrl, self.version, versionResponsePattern, compareFunc)
		return isUpdateAvailable, downloadUrl
	end

	-- Executed when the user clicks the "Options" button while viewing the extension details within the Tracker's UI
	function self.configureOptions()
		previousScreen = SingleExtensionScreen
		EditFavoritesScreen.refreshButtons()
		Program.changeScreenView(EditFavoritesScreen)
	end

	-- Executed only once: When the extension is enabled by the user, and/or when the Tracker first starts up, after it loads all other required files and code
	function self.startup()
		imagesFolderPath = FileManager.getCustomFolderPath() .. EXTENSION_KEY .. FileManager.slash

		-- Make the folder to store the favorites image sources if it doesn't already exist
		if not FileManager.folderExists(imagesFolderPath) then
			FileManager.createFolder(imagesFolderPath)
		end

		self.loadExtensionSettings()
		self.refreshFavoritesSources()
		EditFavoritesScreen.refreshButtons()
	end

	-- Executed only once: When the extension is disabled by the user, necessary to undo any customizations, if able
	function self.unload()
		-- Nothing to unload
	end

	-- Executed once every 30 frames, after most data from game memory is read in
	function self.afterProgramDataUpdate()
		self.refreshFavoritesSources()
	end

	return self
end
return FavoritesAsSources