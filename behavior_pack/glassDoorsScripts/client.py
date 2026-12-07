# -*- coding: utf-8 -*-
import time
import mod.client.extraClientApi as clientApi
from .common import ITEMS, BLOCKS, VANILLA, item_name


class GlassDoorsClient(clientApi.GetClientSystemCls()):
    def __init__(self, namespace, name):
        super(GlassDoorsClient, self).__init__(namespace, name)
        self.player = clientApi.GetLocalPlayerId()
        self.factory = clientApi.GetEngineCompFactory()
        self.session = str(time.time())
        self.sequence = 1
        self.submitted = False
        self.listeners = (("ClientBlockUseEvent", self.on_block_use), ("ClientItemUseOnEvent", self.on_item_use),
                          ("RightClickBeforeClientEvent", self.on_press), ("TapBeforeClientEvent", self.on_press),
                          ("HoldBeforeClientEvent", self.on_press))
        for event, callback in self.listeners:
            self.ListenForEvent(clientApi.GetEngineNamespace(), clientApi.GetEngineSystemName(), event, self, callback)
        whitelist = self.factory.CreateBlockUseEventWhiteList(clientApi.GetLevelId())
        for block in list(BLOCKS) + list(VANILLA):
            whitelist.AddBlockItemListenForUseEvent(block + ":*")
        self.ListenForEvent("emoemcmenpro", "GlassDoorsServer", "DoorSound", self, self.on_sound)
        print("[GlassDoors] client loaded 1.2.12: gesture-authoritative interaction")

    def Destroy(self):
        for event, callback in self.listeners:
            self.UnListenForEvent(clientApi.GetEngineNamespace(), clientApi.GetEngineSystemName(), event, self, callback)
        self.UnListenForEvent("emoemcmenpro", "GlassDoorsServer", "DoorSound", self, self.on_sound)

    def on_press(self, args):
        if not args.get("cancel", False):
            self.sequence += 1
            self.submitted = False

    def forward(self, action, args, item):
        if self.submitted:
            return
        self.submitted = True
        event = dict((key, args[key]) for key in ("x", "y", "z", "face", "clickX", "clickY", "clickZ", "blockName")
                     if key in args)
        event.update(action=action, playerId=self.player, itemName=item_name(item),
                     session=self.session, sequence=self.sequence)
        # Cancel local prediction, then use one authoritative server operation.
        self.NotifyToServer("DoorAction", event)

    def on_item_use(self, args):
        item = args.get("itemDict")
        if item_name(item) in ITEMS:
            args["ret"] = True
            # Either callback may arrive alone or first; the gesture owns both.
            self.forward("item", args, item)

    def on_block_use(self, args):
        name = args.get("blockName")
        item = self.factory.CreateItem(self.player).GetCarriedItem()
        held = item_name(item)
        info = ITEMS.get(held, {})
        building_garage = info.get("kind") == "garage" and name == info.get("block")
        if name in BLOCKS and held and (building_garage or self.factory.CreatePlayer(self.player).isSneaking()):
            # The item event supplies the face needed for adjacent placement.
            return
        if name in BLOCKS or (name in VANILLA and held == "minecraft:glass_pane"):
            args["cancel"] = True
            self.forward("block", args, item)

    def on_sound(self, args):
        factory = clientApi.GetEngineCompFactory()
        if factory.CreateGame(clientApi.GetLevelId()).GetCurrentDimension() != args.get("dimensionId"):
            return
        factory.CreateCustomAudio(clientApi.GetLevelId()).PlayCustomMusic(
            args["sound"], tuple(args["pos"]), 1.0, 1.0, False, None)
