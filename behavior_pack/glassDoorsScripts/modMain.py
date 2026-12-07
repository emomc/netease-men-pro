# -*- coding: utf-8 -*-
from mod.common.mod import Mod
import mod.server.extraServerApi as serverApi
import mod.client.extraClientApi as clientApi


@Mod.Binding(name="emoemcmenproGlassDoors", version="1.1.0")
class GlassDoorsMod(object):
    @Mod.InitServer()
    def init_server(self):
        serverApi.RegisterSystem("emoemcmenpro", "GlassDoorsServer", "glassDoorsScripts.server.GlassDoorsServer")

    @Mod.InitClient()
    def init_client(self):
        clientApi.RegisterSystem("emoemcmenpro", "GlassDoorsClient", "glassDoorsScripts.client.GlassDoorsClient")

    @Mod.DestroyServer()
    def destroy_server(self):
        pass

    @Mod.DestroyClient()
    def destroy_client(self):
        pass
