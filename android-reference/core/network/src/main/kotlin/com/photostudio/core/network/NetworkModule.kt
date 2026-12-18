package com.photostudio.core.network

import dagger.Binds
import dagger.Module
import dagger.Provides
import dagger.hilt.InstallIn
import dagger.hilt.components.SingletonComponent
import javax.inject.Singleton
import okhttp3.Call
import okhttp3.OkHttpClient

@Module
@InstallIn(SingletonComponent::class)
abstract class NetworkModule {

    @Binds
    @Singleton
    abstract fun bindDiscoveryManager(impl: UdpDiscoveryManager): DiscoveryManager

    @Binds
    @Singleton
    abstract fun bindDesktopApiClient(impl: HttpDesktopApiClient): DesktopApiClient

    @Binds
    @Singleton
    abstract fun bindCallFactory(impl: PinnedOkHttpRegistry): Call.Factory

    companion object {
        @Provides
        @Singleton
        fun provideOkHttpClient(factory: OkHttpClientFactory): OkHttpClient {
            return factory.createBaseClient()
        }
    }
}
