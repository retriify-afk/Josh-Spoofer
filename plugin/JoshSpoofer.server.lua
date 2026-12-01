--!nocheck
-- JoshSpoofer Studio plugin. Talks to the JoshSpoofer helper app on 127.0.0.1.
-- Select something -> Spoof / Export -> the helper downloads, reuploads or saves it,
-- and the new ids are swapped in here as they come back (one undo step per batch).

local RunService = game:GetService("RunService")
if not RunService:IsEdit() then
	return
end

local HttpService = game:GetService("HttpService")
local Selection = game:GetService("Selection")
local ChangeHistoryService = game:GetService("ChangeHistoryService")
local ScriptEditorService = game:GetService("ScriptEditorService")
local AssetService = game:GetService("AssetService")
local MarketplaceService = game:GetService("MarketplaceService")

local HEADER = "X-Josh-Spoofer"
local KINDS = { "Animation", "Sound", "Mesh" }

local function setting(name, default)
	local v = plugin:GetSetting(name)
	if v == nil then
		return default
	end
	return v
end

local cfg = {
	Port = setting("Port", 38073),
	-- what to scan for: overwritten by the app's Dashboard toggles on every check-in
	Animation = true,
	Sound = true,
	Mesh = false,
	Scripts = true,
	StrVals = true,
	NumVals = false,
	PlaceIds = setting("PlaceIds", ""),
}
local function save(key, value)
	cfg[key] = value
	plugin:SetSetting(key, value)
end

-------------------------------------------------------------------- UI

local theme = settings().Studio.Theme
local SG = Enum.StudioStyleGuideColor
local painters = {}
local function paint(fn)
	table.insert(painters, fn)
	fn(theme)
end
settings().Studio.ThemeChanged:Connect(function()
	theme = settings().Studio.Theme
	for _, fn in painters do
		fn(theme)
	end
end)

local FONT = Enum.Font.BuilderSans
local ACCENT = Color3.fromRGB(88, 130, 255)
local OK = Color3.fromRGB(70, 200, 120)
local BAD = Color3.fromRGB(235, 90, 90)

local widget = plugin:CreateDockWidgetPluginGui(
	"JoshSpoofer",
	DockWidgetPluginGuiInfo.new(Enum.InitialDockState.Right, false, false, 320, 520, 260, 320)
)
widget.Title = "JoshSpoofer"

local toolbar = plugin:CreateToolbar("JoshSpoofer")
local toggleButton = toolbar:CreateButton("JoshSpoofer", "Show / hide JoshSpoofer", "rbxassetid://134678984421739")
toggleButton.ClickableWhenViewportHidden = true
toggleButton.Click:Connect(function()
	widget.Enabled = not widget.Enabled
end)
widget:GetPropertyChangedSignal("Enabled"):Connect(function()
	toggleButton:SetActive(widget.Enabled)
end)

local function new(class, props, children)
	local inst = Instance.new(class)
	for k, v in props or {} do
		inst[k] = v
	end
	for _, c in children or {} do
		c.Parent = inst
	end
	return inst
end
local function corner(px)
	return new("UICorner", { CornerRadius = UDim.new(0, px or 6) })
end

local root = new("ScrollingFrame", {
	Size = UDim2.fromScale(1, 1),
	BorderSizePixel = 0,
	ScrollBarThickness = 4,
	AutomaticCanvasSize = Enum.AutomaticSize.Y,
	CanvasSize = UDim2.new(),
	Parent = widget,
}, {
	new("UIListLayout", { Padding = UDim.new(0, 8), SortOrder = Enum.SortOrder.LayoutOrder }),
	new("UIPadding", {
		PaddingTop = UDim.new(0, 10),
		PaddingBottom = UDim.new(0, 10),
		PaddingLeft = UDim.new(0, 10),
		PaddingRight = UDim.new(0, 10),
	}),
})
paint(function(t)
	root.BackgroundColor3 = t:GetColor(SG.MainBackground)
end)

local order = 0
local function nextOrder()
	order += 1
	return order
end

local function label(text, size, dim, parent)
	local l = new("TextLabel", {
		Text = text,
		Font = FONT,
		TextSize = size or 14,
		BackgroundTransparency = 1,
		TextXAlignment = Enum.TextXAlignment.Left,
		TextWrapped = true,
		AutomaticSize = Enum.AutomaticSize.Y,
		Size = UDim2.new(1, 0, 0, 0),
		LayoutOrder = nextOrder(),
		Parent = parent or root,
	})
	paint(function(t)
		l.TextColor3 = t:GetColor(dim and SG.DimmedText or SG.MainText)
	end)
	return l
end

local function row(height)
	return new("Frame", {
		Size = UDim2.new(1, 0, 0, height or 28),
		BackgroundTransparency = 1,
		LayoutOrder = nextOrder(),
		Parent = root,
	}, {
		new("UIListLayout", {
			FillDirection = Enum.FillDirection.Horizontal,
			Padding = UDim.new(0, 6),
			SortOrder = Enum.SortOrder.LayoutOrder,
		}),
	})
end

local function button(parent, text, primary, width, onClick)
	local b = new("TextButton", {
		Text = text,
		Font = FONT,
		TextSize = 15,
		AutoButtonColor = true,
		Size = UDim2.new(width, -4, 1, 0),
		Parent = parent,
	}, { corner(6) })
	paint(function(t)
		b.BackgroundColor3 = primary and ACCENT or t:GetColor(SG.Button)
		b.TextColor3 = primary and Color3.new(1, 1, 1) or t:GetColor(SG.ButtonText)
	end)
	b.Activated:Connect(onClick)
	return b
end

local function input(parent, placeholder, text, width, onCommit)
	local box = new("TextBox", {
		PlaceholderText = placeholder,
		Text = text,
		Font = FONT,
		TextSize = 14,
		ClearTextOnFocus = false,
		TextXAlignment = Enum.TextXAlignment.Left,
		Size = UDim2.new(width, -4, 1, 0),
		Parent = parent,
	}, { corner(6), new("UIPadding", { PaddingLeft = UDim.new(0, 8) }) })
	local stroke = new("UIStroke", { Thickness = 1, ApplyStrokeMode = Enum.ApplyStrokeMode.Border, Parent = box })
	paint(function(t)
		box.BackgroundColor3 = t:GetColor(SG.InputFieldBackground)
		box.TextColor3 = t:GetColor(SG.MainText)
		box.PlaceholderColor3 = t:GetColor(SG.DimmedText)
		stroke.Color = t:GetColor(SG.Border)
	end)
	box.FocusLost:Connect(function()
		onCommit(box)
	end)
	return box
end

-- header + status
local statusRow = row(22)
local dot = new("Frame", { Size = UDim2.fromOffset(10, 10), Position = UDim2.fromOffset(0, 6), Parent = statusRow }, { corner(5) })
local statusText = new("TextLabel", {
	Text = "Looking for the helper...",
	Font = FONT,
	TextSize = 14,
	BackgroundTransparency = 1,
	TextXAlignment = Enum.TextXAlignment.Left,
	Size = UDim2.new(1, -16, 1, 0),
	Parent = statusRow,
})
paint(function(t)
	statusText.TextColor3 = t:GetColor(SG.MainText)
end)

label("What to scan for is set in the JoshSpoofer app (Dashboard).", 12, true)

label("SELECTION", 12, true)
local selRow1 = row(34)
local selRow2 = row(30)
label("WHOLE GAME", 12, true)
local gameRow = row(30)

label("PROGRESS", 12, true)
local bar = new("Frame", { Size = UDim2.new(1, 0, 0, 8), LayoutOrder = nextOrder(), Parent = root }, { corner(4) })
local fill = new("Frame", { Size = UDim2.fromScale(0, 1), BackgroundColor3 = ACCENT, Parent = bar }, { corner(4) })
paint(function(t)
	bar.BackgroundColor3 = t:GetColor(SG.InputFieldBackground)
end)
local progressText = label("Idle", 13, true)

local logBox = new("ScrollingFrame", {
	Size = UDim2.new(1, 0, 0, 150),
	BorderSizePixel = 0,
	ScrollBarThickness = 4,
	AutomaticCanvasSize = Enum.AutomaticSize.Y,
	CanvasSize = UDim2.new(),
	LayoutOrder = nextOrder(),
	Parent = root,
}, {
	corner(6),
	new("UIListLayout", { SortOrder = Enum.SortOrder.LayoutOrder, Padding = UDim.new(0, 2) }),
	new("UIPadding", { PaddingLeft = UDim.new(0, 6), PaddingTop = UDim.new(0, 4), PaddingRight = UDim.new(0, 6) }),
})
paint(function(t)
	logBox.BackgroundColor3 = t:GetColor(SG.InputFieldBackground)
end)

local logCount = 0
local function log(text, isError)
	logCount += 1
	local l = new("TextLabel", {
		Text = os.date("%H:%M:%S ") .. text,
		Font = FONT,
		TextSize = 13,
		BackgroundTransparency = 1,
		TextXAlignment = Enum.TextXAlignment.Left,
		TextWrapped = true,
		AutomaticSize = Enum.AutomaticSize.Y,
		Size = UDim2.new(1, 0, 0, 0),
		LayoutOrder = logCount,
		TextColor3 = isError and BAD or theme:GetColor(SG.MainText),
		Parent = logBox,
	})
	local kids = logBox:GetChildren()
	if #kids > 203 then -- 200 lines + layout/padding/corner
		for _, c in kids do
			if c:IsA("TextLabel") and c.LayoutOrder <= logCount - 200 then
				c:Destroy()
			end
		end
	end
	task.defer(function()
		logBox.CanvasPosition = Vector2.new(0, 1e6)
	end)
	if isError then
		warn("[JoshSpoofer] " .. text)
	end
	return l
end

label("SETTINGS", 12, true)
local setRow = row(28)
input(setRow, "Port", tostring(cfg.Port), 0.3, function(box)
	local p = tonumber(box.Text)
	if p and p >= 1024 and p <= 49151 then
		save("Port", p)
	else
		box.Text = tostring(cfg.Port)
		log("Port must be 1024-49151", true)
	end
end)
input(setRow, "Extra place ids for downloads (comma separated)", cfg.PlaceIds, 0.7, function(box)
	box.Text = box.Text:gsub("[^%d,]", "")
	save("PlaceIds", box.Text)
end)
label("Extra place ids help download assets that only some of your places can use.", 12, true)

-------------------------------------------------------------------- bridge

local function request(method, path, body)
	local ok, res = pcall(HttpService.RequestAsync, HttpService, {
		Url = ("http://127.0.0.1:%d%s"):format(cfg.Port, path),
		Method = method,
		Headers = { [HEADER] = "1", ["Content-Type"] = "application/json" },
		Body = body and HttpService:JSONEncode(body) or nil,
	})
	if not ok then
		return nil, tostring(res)
	end
	local okJson, data = pcall(HttpService.JSONDecode, HttpService, res.Body)
	if not res.Success then
		return nil, (okJson and type(data) == "table" and data.error) or ("HTTP " .. res.StatusCode)
	end
	if not okJson then
		return nil, "bad reply from helper"
	end
	return data
end

-------------------------------------------------------------------- finding ids

local ASSET = {
	Animation = { "AnimationId", "Animation" },
	Sound = { "SoundId", "Sound" },
	MeshPart = { "MeshId", "Mesh" },
	SpecialMesh = { "MeshId", "Mesh" },
	CharacterMesh = { "MeshId", "Mesh" },
	AudioPlayer = { "AssetId", "Sound" }, -- new audio API
}

-- AudioPlayer's id property has been called AssetId and Asset; use whichever this Studio has
local function idProp(inst, prop)
	if inst.ClassName == "AudioPlayer" then
		for _, p in { "AssetId", "Asset" } do
			if pcall(function()
				return inst[p]
			end) then
				return p
			end
		end
	end
	return prop
end

-- newer Studio keeps some ids in Content properties instead of the old string ones
local CONTENT_PROP = { Sound = "AudioContent", MeshPart = "MeshContent" }

local function contentUri(inst)
	local cp = CONTENT_PROP[inst.ClassName]
	if not cp then
		return nil
	end
	local ok, uri = pcall(function()
		return inst[cp].Uri
	end)
	return ok and uri or nil, cp
end

local function validId(n)
	return n ~= nil and n % 1 == 0 and n >= 1e6 and n < 1e15 -- 7 to 15 digits
end

-- URLs like ?version=1&id=123 -> the longest valid digit run is the id
local function bestId(s)
	local best, bestLen = nil, 0
	for d in string.gmatch(tostring(s), "%d+") do
		local n = tonumber(d)
		if validId(n) and #d > bestLen then
			best, bestLen = n, #d
		end
	end
	return best
end

-- -> id, and the raw text it looked at (for the "why was this skipped" message)
local function readId(inst, prop)
	local ok, v = pcall(function()
		return inst[prop]
	end)
	local id = ok and bestId(v)
	if id then
		return id
	end
	local uri = contentUri(inst)
	if uri and bestId(uri) then
		return bestId(uri)
	end
	return nil, (uri and uri ~= "") and uri or (ok and tostring(v) or "unreadable")
end

local function idsInText(s)
	local out, seen = {}, {}
	for d in string.gmatch(s, "%d+") do
		local n = tonumber(d)
		if validId(n) and not seen[n] then
			seen[n] = true
			table.insert(out, n)
		end
	end
	return out
end

-- names from the root (included) down to inst: this is the folder tree on disk
local function pathOf(inst, rootInst)
	local parts = {}
	local cur = inst
	while cur and cur ~= game do
		table.insert(parts, 1, cur.Name)
		if cur == rootInst then
			break
		end
		cur = cur.Parent
	end
	return parts
end

local function collect(roots)
	local items, refs, seen, skipped = {}, {}, {}, {}
	local function skip(inst, why)
		if #skipped < 5 then
			table.insert(skipped, ("%s (%s): %s"):format(inst.Name, inst.ClassName, why))
		end
	end
	local function add(inst, id, kind, rootInst, withIdSuffix)
		local path = pathOf(inst, rootInst)
		if withIdSuffix then
			path[#path] = path[#path] .. "_" .. ("%d"):format(id)
		end
		table.insert(items, { id = id, kind = kind, path = path, class = inst.ClassName })
		refs[id] = refs[id] or {}
		table.insert(refs[id], inst)
	end
	local function visit(inst, rootInst)
		if seen[inst] then
			return
		end
		seen[inst] = true
		local a = ASSET[inst.ClassName]
		if a then
			if not cfg[a[2]] then
				skip(inst, a[2] .. " is switched off under Asset types")
			else
				local id, raw = readId(inst, idProp(inst, a[1]))
				if id then
					add(inst, id, a[2], rootInst)
				else
					skip(inst, ('no 7-15 digit asset id in "%s"'):format(raw))
				end
			end
		elseif inst:IsA("LuaSourceContainer") then
			if cfg.Scripts then
				for _, id in idsInText(inst.Source) do
					add(inst, id, "auto", rootInst, true)
				end
			end
		elseif inst:IsA("StringValue") then
			if cfg.StrVals then
				for _, id in idsInText(inst.Value) do
					add(inst, id, "auto", rootInst, true)
				end
			end
		elseif inst:IsA("NumberValue") or inst:IsA("IntValue") then
			if cfg.NumVals and validId(inst.Value) then
				add(inst, inst.Value, "auto", rootInst, true)
			end
		end
	end
	for _, r in roots do
		local ok, err = pcall(visit, r, r)
		if not ok then
			skip(r, tostring(err))
		end
		local okDesc, desc = pcall(r.GetDescendants, r)
		if okDesc then
			for _, d in desc do
				pcall(visit, d, r) -- some services refuse reads; skip them
			end
		end
	end
	return items, refs, skipped
end

-------------------------------------------------------------------- swapping ids

local function swapToken(s, old, new)
	return (string.gsub(s, "%f[%d]" .. old .. "%f[%D]", new))
end

local function applyPairs(pairList, refs)
	local recording = ChangeHistoryService:TryBeginRecording("JoshSpoofer: swap ids")
	local scripts, count = {}, 0
	for _, p in pairList do
		local old, new = ("%d"):format(p.oldId), ("%d"):format(p.newId)
		for _, inst in refs[p.oldId] or {} do
			local ok, err = pcall(function()
				if inst:IsA("LuaSourceContainer") then
					scripts[inst] = scripts[inst] or {}
					table.insert(scripts[inst], { old, new })
					return
				elseif inst:IsA("Animation") then
					inst.AnimationId = swapToken(inst.AnimationId, old, new)
				elseif inst:IsA("Sound") then
					local token = "%f[%d]" .. old .. "%f[%D]"
					local uri, cp = contentUri(inst)
					if string.find(inst.SoundId, token) then
						inst.SoundId = swapToken(inst.SoundId, old, new)
					elseif uri and string.find(uri, token) then
						inst[cp] = Content.fromUri(swapToken(uri, old, new))
					end
				elseif inst.ClassName == "AudioPlayer" then
					local prop = idProp(inst, "AssetId")
					inst[prop] = swapToken(inst[prop], old, new)
				elseif inst:IsA("SpecialMesh") then
					inst.MeshId = swapToken(inst.MeshId, old, new)
				elseif inst:IsA("CharacterMesh") then
					inst.MeshId = p.newId
				elseif inst:IsA("MeshPart") then
					local fresh = AssetService:CreateMeshPartAsync(Content.fromAssetId(p.newId))
					inst:ApplyMesh(fresh) -- keeps every property, child, joint and attribute
					fresh:Destroy()
				elseif inst:IsA("StringValue") then
					inst.Value = swapToken(inst.Value, old, new)
				elseif inst:IsA("NumberValue") or inst:IsA("IntValue") then
					inst.Value = p.newId
				end
				count += 1
			end)
			if not ok then
				log(("Couldn't swap %s: %s"):format(inst:GetFullName(), tostring(err)), true)
			end
		end
	end
	for inst, list in scripts do
		local ok, err = pcall(ScriptEditorService.UpdateSourceAsync, ScriptEditorService, inst, function(src)
			for _, pr in list do
				src = swapToken(src, pr[1], pr[2])
			end
			return src
		end)
		if ok then
			count += 1
		else
			log(("Script %s: %s (allow Script Injection for JoshSpoofer)"):format(inst:GetFullName(), tostring(err)), true)
		end
	end
	if recording then
		ChangeHistoryService:FinishRecording(recording, Enum.FinishRecordingOperation.Commit)
	end
	return count
end

-------------------------------------------------------------------- jobs

local connected, busy, activeJob, alive = false, false, nil, true

local function setProgress(done, total, text)
	fill.Size = UDim2.fromScale(total > 0 and done / total or 0, 1)
	progressText.Text = text or ("%d / %d assets"):format(done, total)
end

local function creatorInfo()
	local id, isGroup = game.CreatorId, game.CreatorType == Enum.CreatorType.Group
	if id == 0 and game.PlaceId ~= 0 then
		local ok, info = pcall(MarketplaceService.GetProductInfo, MarketplaceService, game.PlaceId)
		if ok and info.Creator then
			id, isGroup = info.Creator.CreatorTargetId, info.Creator.CreatorType == "Group"
		end
	end
	return id, isGroup
end

local function extraPlaceIds()
	local out = {}
	for d in string.gmatch(cfg.PlaceIds, "%d+") do
		table.insert(out, tonumber(d))
	end
	return out
end

local ACTION_TEXT = { reupload = "Spoof", export = "Export", both = "Spoof + export" }

local function run(action, scope)
	if busy then
		log("Busy: wait for the current job to finish.", true)
		return
	end
	if not connected then
		log("Helper isn't running. Start JoshSpoofer on your PC.", true)
		return
	end
	local roots = scope == "game" and game:GetChildren() or Selection:Get()
	if #roots == 0 then
		log("Select something first.", true)
		return
	end
	local types = {}
	for _, k in KINDS do
		if cfg[k] then
			table.insert(types, k)
		end
	end
	if #types == 0 then
		log("Turn on at least one asset type.", true)
		return
	end
	local items, refs, skipped = collect(roots)
	if scope == "game" then
		-- whole game: exports go in <game name>\Workspace\..., not straight into the export folder
		for _, it in items do
			table.insert(it.path, 1, game.Name)
		end
	end
	if #items == 0 then
		log("No asset ids found in " .. (scope == "game" and "the game." or "the selection."), true)
		for _, why in skipped do
			log("  " .. why, true)
		end
		return
	end
	local creatorId, isGroup = creatorInfo() -- for the ID map only; the chosen API key decides the uploads' owner
	busy = true
	local res, err = request("POST", "/job", {
		action = action,
		items = items,
		types = types,
		creatorId = creatorId,
		isGroup = isGroup,
		placeId = game.PlaceId,
		placeIds = extraPlaceIds(),
		label = scope == "game" and game.Name or roots[1].Name,
		place = game.Name,
	})
	if not res then
		busy = false
		log("Helper refused the job: " .. tostring(err), true)
		return
	end
	activeJob = { id = res.jobId, refs = refs, from = 0, action = action, swapped = 0 }
	setProgress(0, 1, "Starting...")
	log(("%s: sent %d ids from %s"):format(ACTION_TEXT[action], #items, scope == "game" and "the game" or (#roots .. " selected")))
end

local function finish(st)
	local parts = {}
	if activeJob.action ~= "export" then
		table.insert(parts, ("%d swapped"):format(activeJob.swapped))
	end
	if activeJob.action ~= "reupload" then
		table.insert(parts, ("%d files saved"):format(st.files or 0))
	end
	table.insert(parts, ("%d errors"):format(#st.errors))
	log((st.status == "failed" and "Failed: " or "Done: ") .. table.concat(parts, ", "), #st.errors > 0)
	for _, e in st.errors do
		log("  " .. e, true)
	end
	setProgress(st.done, math.max(st.total, 1), st.status == "failed" and "Failed" or "Done")
	busy, activeJob = false, nil
end

button(selRow1, "Spoof selection", true, 0.5, function()
	run("reupload", "selection")
end)
button(selRow1, "Export selection", true, 0.5, function()
	run("export", "selection")
end)
button(selRow2, "Spoof + export selection", false, 1, function()
	run("both", "selection")
end)
button(gameRow, "Spoof game", false, 0.5, function()
	run("reupload", "game")
end)
button(gameRow, "Export game", false, 0.5, function()
	run("export", "game")
end)

-- bindable in File > Advanced > Customize Shortcuts
for _, a in {
	{ "SpoofSelection", "Spoof selection", "reupload" },
	{ "ExportSelection", "Export selection", "export" },
	{ "SpoofExportSelection", "Spoof + export selection", "both" },
} do
	local action = plugin:CreatePluginAction("JoshSpoofer_" .. a[1], "JoshSpoofer: " .. a[2], a[2], "", true)
	action.Triggered:Connect(function()
		run(a[3], "selection")
	end)
end

local function setConnected(on)
	if on == connected then
		return
	end
	connected = on
	dot.BackgroundColor3 = on and OK or BAD
	statusText.Text = on and ("Connected to helper on port " .. cfg.Port) or "Helper not running (start JoshSpoofer)"
end
dot.BackgroundColor3 = BAD

task.spawn(function()
	while alive do
		local res = request("GET", "/ping")
		setConnected(res ~= nil)
		if res and type(res.options) == "table" then
			for k, v in res.options do
				if type(v) == "boolean" then
					cfg[k] = v
				end
			end
		end
		if res then
			for _, c in res.commands or {} do
				if c.cmd == "run" and ACTION_TEXT[c.action] then
					task.spawn(run, c.action, c.scope == "game" and "game" or "selection")
				end
			end
		end
		if activeJob then
			local st, err = request("GET", ("/job/%s?from=%d"):format(activeJob.id, activeJob.from))
			if not st and err == "not found" then
				log("The helper lost this job (was it restarted?).", true)
				busy, activeJob = false, nil
			elseif st then
				if #st.pairs > 0 then
					activeJob.from += #st.pairs
					activeJob.swapped += applyPairs(st.pairs, activeJob.refs)
				end
				setProgress(st.done, math.max(st.total, 1))
				if st.status ~= "running" then
					finish(st)
				end
			end
		end
		task.wait(0.5)
	end
end)

plugin.Unloading:Connect(function()
	alive = false
end)
